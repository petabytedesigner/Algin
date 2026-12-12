"""GJ.3 frozen one-factor research study. No transport or order authorization."""
import argparse, json, tempfile, zipfile, subprocess
from collections import Counter
from dataclasses import replace
from datetime import timedelta
from decimal import Decimal as D, ROUND_CEILING, ROUND_FLOOR
from pathlib import Path
from contextlib import contextmanager
from research.algin_v2.g_work import inputs, replay, event_replay, run
from research.algin_v2.f_work import model as f
from research.algin_v2.e_work import policy as e
from .variant_scan import StudyScanner,SCAN_IDS

ARCHIVE_SHA='d3221893b2fb6ab4bfc64cabd1dbcfb93d1aa968bdba0cc564322bcb368852a0'
FIXED=('S14','C1','C2','C3','M10','M30')
IDS=('S0',)+tuple(x for x in SCAN_IDS if x!='S8')+FIXED
NOT_RUN={'S3':'gradual cross causal definition not approved','S10':'clock and closure coverage unverified','S12':'fresh quote wait state not yet specified/tested','S13':'tradeability outside session unverified','S15':'requires J.3 event model'}
class StudyEngine(event_replay.EventReplay):
    def __init__(self,id,ledger,trace,windows):
        super().__init__(ledger,trace,windows)
        self.id=id
    def plan(self,candidate,t,q):
        # Request metadata distinguishes mask/target only in research;
        # the original E evaluator and all risk gates stay in effect.
        req=self.request(candidate,t,q)
        if self.id in ('M10','M30','S14'):req['gj3_scenario']=self.id
        result=e.replay_adapter(req)
        if self.id=='S14' and result['status']=='PREVIEW':
            p=result['plan'];b,s=D(p['worst_entry']),D(p['stop']);long=candidate['direction']=='LONG'
            p['target_gross']=str((b+(1 if long else -1)*2*abs(b-s)).quantize(D('.00001'),rounding=ROUND_CEILING if long else ROUND_FLOOR))
        return result

class Scenario:
    def __init__(self,id,windows,out):
        self.id=id;self.decisions=Counter();self.count=0;self.trades={};self.dd=D(0);self.peak=D(10000);self.unknown=0
        self.quality=Counter();self.reserved={};self.cash=D(10000);self.policy=replay.POLICY;self.costs=dict(replay.COSTS);self.e_policy=e.POLICY
        if id=='C1':
            self.policy=replace(self.policy,exit_slip_pips='2');self.costs['exit_slippage_pips']='2'
        if id=='C2':
            self.policy=replace(self.policy,variable_cost_per_unit_side='.00002');self.costs['variable_cost_per_unit_home']='.00004'
        if id=='C3':
            self.policy=replace(self.policy,spread_cap_pips='1.5');self.e_policy=dict(e.POLICY,spread_max_pips='1.5')
        if id=='M30':windows=[((e.utc(a)-timedelta(minutes=20)).isoformat(),(e.utc(b)+timedelta(minutes=20)).isoformat()) for a,b in windows]
        self.e_sha=e.sha(self.e_policy)
        self.ledger=replay.Ledger(self.event)
        self.out=out
        self.engine=StudyEngine(id,self.ledger,self.trace,windows)
    @contextmanager
    def context(self):
        old=(replay.POLICY,event_replay.POLICY,replay.COSTS,e.POLICY,e.POLICY_SHA,e.news)
        replay.POLICY=event_replay.POLICY=self.policy;replay.COSTS=self.costs;e.POLICY=self.e_policy;e.POLICY_SHA=self.e_sha
        if self.id in ('M10','M30'):
            def mask(t,profile,n):
                if any(e.utc(a)<=t<e.utc(b) for a,b in n['windows']):return 'NEWS_WINDOW_RETROSPECTIVE',False
                return 'NEWS_OFF_OUTSIDE_MASK_NOT_CLEARANCE',True
            e.news=mask
        try:yield
        finally:replay.POLICY,event_replay.POLICY,replay.COSTS,e.POLICY,e.POLICY_SHA,e.news=old
    def call(self,name,*args):
        if self.id not in ('C1','C2','C3','M10','M30'):return getattr(self.engine,name)(*args)
        with self.context():return getattr(self.engine,name)(*args)
    def trace(self,x):
        if x['kind']=='CANDIDATE':self.count+=1
        if x['kind']=='QUOTE_QUALITY':self.quality[x['reason']]+=1
        if x['kind']=='DECISION':
            self.decisions[x['status']]+=1
            if x['status']=='RESERVED_MODELED':self.reserved[x['setup_id']]=x['plan']['reserved_risk_home']
            with self.out.open('a') as h:h.write(f.encode(dict(scenario=self.id,**x))+'\n')
    def event(self,record):
        x=record['event'];k=x['kind'];s=self.ledger.state
        if k=='OPEN':
            self.cash-=D(x['fee']);self.trades[x['trade']]=dict(open=x['time'],entry=x['price'],units=x['units'],direction=s['trade']['direction'],reserved_risk=self.reserved[x['trade']],mfe='0',mae='0',fees=x['fee'],financing='0')
        elif k=='MARK':
            p=s['trade'];r=self.trades[p['id']];v=(D(x['bid'])-p['entry'] if p['direction']=='LONG' else p['entry']-D(x['ask']))*p['units']
            r['mfe']=str(max(D(r['mfe']),v));r['mae']=str(min(D(r['mae']),v))
        elif k=='REDUCE':
            self.cash+=D(x['gross'])-D(x['fee']);r=self.trades[x['trade']]
            r.update(close=x['time'],exit=x['price'],gross=x['gross'],fees=str(D(r['fees'])+D(x['fee'])),net=str(s['closed'][-1]['net']),net_R=str(s['closed'][-1]['net']/D(r['reserved_risk'])))
        elif k=='FINANCING':
            self.cash+=D(x['amount']);r=self.trades[x['trade']];r['financing']=str(D(r['financing'])+D(x['amount']))
        if self.cash!=s['balance']:raise ValueError('independent cash mismatch')
        nav,_=f.value(s,e.utc(x['time']))
        if nav is None:self.unknown+=1
        else:
            self.peak=max(self.peak,nav);self.dd=max(self.dd,(self.peak-nav)/self.peak*100)
    def summary(self):
        s=self.ledger.state;nets=[D(t['net']) for t in self.trades.values() if 'net' in t]
        win=sum(v>0 for v in nets);loss=sum(v<0 for v in nets);gp=sum((v for v in nets if v>0),D(0));gl=-sum((v for v in nets if v<0),D(0))
        return dict(candidates=self.count,entries=len(self.trades),closed=len(nets),wins=win,losses=loss,
            known_cash=str(self.cash),net_closed=str(sum(nets,D(0))),final_nav=None if self.engine.halted or self.engine.active else str(s['balance']),
            halt=self.engine.halted,profit_factor=str(gp/gl) if gl else None,
            expectancy=str(sum(nets,D(0))/len(nets)) if nets else None,
            observed_drawdown_pct=str(self.dd),unknown_nav_events=self.unknown,
            decisions=dict(self.decisions),quote_quality=dict(self.quality),ledger_sha256=self.ledger.digest,ledger_seq=self.ledger.seq,trades=self.trades)

def execute(a):
    inputs.checked(a.archive,ARCHIVE_SHA);manifest=inputs.load_manifest()
    a.output.mkdir(parents=True,exist_ok=False);windows=run.load_windows()
    out=a.output/'decisions.jsonl';candidates=a.output/'candidates.jsonl'
    scan=StudyScanner(inputs.sha(inputs.MANIFEST));scenarios={id:Scenario(id,windows,out) for id in IDS}
    checkpoints=[];shadows=[];fixed_ids={}
    with zipfile.ZipFile(a.archive) as z:
        # Independent S11 episodes selected solely from pre-existing G denial evidence.
        for row in manifest['months']:
            month=row['month']
            for x in map(json.loads,z.read(month+'/decisions.jsonl').splitlines()):
                if x['kind']=='DECISION' and x['status']=='LOSS_STREAK_LIMIT':fixed_ids[x['setup_id']]='S11_'+str(len(fixed_ids)+1)
        for id in fixed_ids.values():scenarios[id]=Scenario(id,windows,out)
        for i,row in enumerate(manifest['months']):
            month=row['month'];start=inputs.month_boundary(month);end=inputs.month_boundary(inputs.following(month))
            with tempfile.TemporaryDirectory() as tmp:
                raw,bars=inputs.prepare_month(row,Path(tmp),a.aggregator.resolve(),a.input_dir)
                due=[];base=[];counts=Counter()
                for bar in bars:
                    winners,c=scan.feed(bar);shadows.extend(c)
                    for id,cand in winners.items():
                        if cand is None or id=='S8':continue
                        t=inputs.millis(e.utc(cand['decision_time']))
                        if not start<t<=end:raise ValueError('outside month')
                        due.append((t,id,cand));counts[id]+=1
                        with candidates.open('a') as h:h.write(f.encode(dict(scenario=id,candidate=cand))+'\n')
                        if id=='S0':
                            base.append(cand)
                            for fixed in FIXED:due.append((t,fixed,cand))
                            if cand['setup_id'] in fixed_ids:due.append((t,fixed_ids[cand['setup_id']],cand))
                archived=[x['candidate'] for x in map(json.loads,z.read(month+'/decisions.jsonl').splitlines()) if x['kind']=='CANDIDATE']
                if base!=archived:raise ValueError('S0 candidate parity '+month)
                due.sort(key=lambda x:(x[0],x[1]));it=iter(due);nxt=next(it,None);prev=None;active=set();ticks=0
                if i==0:
                    for s in scenarios.values():s.call('start',start,'10000')
                else:active={id for id,s in scenarios.items() if s.engine.active and not s.engine.halted}
                def sync(s):
                    if prev is not None and (s.engine.last_quote is None or tuple(prev[:2])>tuple(s.engine.last_quote[:2])):s.call('quote',prev)
                def signal(item):
                    t,id,cand=item;s=scenarios[id];sync(s);s.call('signal',t,cand)
                    if s.engine.active and not s.engine.halted:active.add(id)
                    else:active.discard(id)
                for q in inputs.ticks(raw):
                    ticks+=1
                    if not start<=q[0]<end:raise ValueError('quote outside month')
                    while nxt is not None and nxt[0]<=q[0]:
                        signal(nxt);nxt=next(it,None)
                    for id in tuple(active):
                        s=scenarios[id];s.call('quote',q)
                        if not s.engine.active or s.engine.halted:active.discard(id)
                    prev=q
                if ticks!=row['rows']:raise ValueError('tick count')
                for s in scenarios.values():sync(s)
                while nxt is not None:signal(nxt);nxt=next(it,None)
                for s in scenarios.values():s.call('end' if i==len(manifest['months'])-1 else 'advance',end)
                cp=json.loads(z.read(month+'/checkpoint.json'));b=scenarios['S0'].ledger
                if (b.seq,b.digest)!=(cp['ledger_seq'],cp['ledger_sha256']):raise ValueError('S0 ledger parity '+month)
                checkpoints.append(dict(month=month,ticks=ticks,bars=len(bars),candidate_counts=dict(counts),baseline_parity=True,
                    ledgers={id:dict(sha=s.ledger.digest,seq=s.ledger.seq,cash=str(s.cash)) for id,s in scenarios.items()}))
                run.write_json(a.output/'checkpoints.json',checkpoints)
                print(month,'parity PASS',dict(counts),flush=True)
    run.write_json(a.output/'shadow_c.json',shadows)
    summary=dict(research_only=True,performance_certified=False,holdout=False,
        commit=subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(),manifest_sha=inputs.sha(inputs.MANIFEST),
        archive_sha=ARCHIVE_SHA,months=len(checkpoints),ticks=sum(x['ticks'] for x in checkpoints),bars=sum(x['bars'] for x in checkpoints),
        baseline_parity=True,not_run=NOT_RUN,shadow_c=len(shadows),independent_episodes=fixed_ids,
        scanner_counts={id:dict(v.counts) for id,v in scan.variants.items()},scenarios={id:s.summary() for id,s in scenarios.items()})
    run.write_json(a.output/'summary.json',summary)
    print('GJ3_COMPACT '+f.encode(dict(months=summary['months'],ticks=summary['ticks'],bars=summary['bars'],shadow_c=summary['shadow_c'],not_run=NOT_RUN,scenarios={k:{i:v for i,v in x.items() if i not in ('trades','ledger_sha256','ledger_seq')} for k,x in summary['scenarios'].items()})),flush=True)

def main():
    p=argparse.ArgumentParser();p.add_argument('--archive',type=Path,required=True);p.add_argument('--aggregator',type=Path,required=True);p.add_argument('--output',type=Path,required=True);p.add_argument('--input-dir',type=Path)
    execute(p.parse_args())
if __name__=='__main__':main()
