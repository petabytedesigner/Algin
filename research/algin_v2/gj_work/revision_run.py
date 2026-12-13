"""Pre-registered GJ revision replay across the immutable historical 46 months."""
import argparse,json,tempfile,zipfile,subprocess
from pathlib import Path
from collections import Counter,defaultdict
from research.algin_v2.g_work import inputs,run
from research.algin_v2.e_work import policy as e
from research.algin_v2.f_work import model as f
from .variant_study import ARCHIVE_SHA
from .revision import RevisionScanner,RevisionScenario,locked,recovery_receipt,evaluate_recovery

PRIOR_SHA='38f5a730f7082c249dfffa64f42dc9fa9ebbb0183a6c012f7faf8d178524803f'
MAPPING={'S0':'S0','S6a':'S6a','S6b':'S6b','R1':'R1','R3':'R3','R5':'S0','R4':'R3','R4C1':'R3','R4C2':'R3',
         'S0_SHADOW':'S0','R4_SHADOW':'R3'}
SHADOW={'S0_SHADOW':'S0','R4_SHADOW':'R4'}
STABLE={'R5','R4','R4C1','R4C2','R4_SHADOW'}


def tracked(s):return not s.engine.halted and (s.engine.active or bool(getattr(s.engine,'wait',None)))


def execute(a):
    inputs.checked(a.archive,ARCHIVE_SHA);inputs.checked(a.prior,PRIOR_SHA);manifest=inputs.load_manifest()
    a.output.mkdir(parents=True,exist_ok=False);windows=run.load_windows()
    out=a.output/'decisions.jsonl';candidates=a.output/'candidates.jsonl'
    def append(path,x):
        with path.open('a') as h:h.write(f.encode(x)+'\n')
    scan=RevisionScanner(inputs.sha(inputs.MANIFEST))
    scenarios={id:RevisionScenario(id,windows,out,id in STABLE, {'R4C1':'C1','R4C2':'C2'}.get(id)) for id in MAPPING}
    checkpoints=[];locks={};recovery={};due_counts=Counter();ignored_shadow=Counter()
    with zipfile.ZipFile(a.archive) as z,zipfile.ZipFile(a.prior) as old:
        old_months=json.loads(old.read('checkpoints.json'))
        old_candidates=defaultdict(list)
        for x in map(json.loads,old.read('candidates.jsonl').splitlines()):
            if x['scenario'] in ('S0','S6a','S6b'):
                old_candidates[x['scenario']].append(x['candidate'])
        checked=defaultdict(list)
        def capture(id):
            s=scenarios[id]
            if id not in locks and locked(s):
                receipt=recovery_receipt(s)
                locks[id]=receipt
                # Never change original loss counter, NAV, peak, daily loss, risk or ledger.
                if id in SHADOW.values():
                    for shadow,parent in SHADOW.items():
                        if parent==id:recovery[shadow]=receipt
        for i,row in enumerate(manifest['months']):
            month=row['month'];start=inputs.month_boundary(month);end=inputs.month_boundary(inputs.following(month))
            with tempfile.TemporaryDirectory() as tmp:
                raw,bars=inputs.prepare_month(row,Path(tmp),a.aggregator.resolve(),a.input_dir)
                due=[];base=[];counts=Counter()
                for bar in bars:
                    winners=scan.feed(bar)
                    for id,c in winners.items():
                        if c is None:continue
                        t=inputs.millis(e.utc(c['decision_time']))
                        if not start<t<=end:raise ValueError('signal outside month')
                        if id=='S0':base.append(c)
                        if id in ('S0','S6a','S6b'):checked[id].append(c)
                        for scenario,source in MAPPING.items():
                            if source==id:due.append((t,scenario,c))
                archived=[x['candidate'] for x in map(json.loads,z.read(month+'/decisions.jsonl').splitlines()) if x['kind']=='CANDIDATE']
                if base!=archived:raise ValueError('S0 candidate parity '+month)
                due.sort(key=lambda x:(x[0],x[1]));it=iter(due);nxt=next(it,None);prev=None;ticks=0
                if i==0:
                    for s in scenarios.values():s.call('start',start,'10000')
                active={id for id,s in scenarios.items() if tracked(s)}
                def sync(id):
                    s=scenarios[id]
                    if prev is not None and (s.engine.last_quote is None or tuple(prev[:2])>tuple(s.engine.last_quote[:2])):
                        s.call('quote',prev);capture(id)
                def dispatch(item):
                    t,id,c=item;s=scenarios[id];due_counts[id]+=1
                    if id in SHADOW:
                        r=recovery.get(id)
                        if not r or r['status']!='SHADOW_VALIDATION_ONLY' or t<=inputs.millis(e.utc(r['observed_at'])):
                            ignored_shadow[id]+=1;return
                    sync(id);counts[id]+=1;append(candidates,dict(scenario=id,candidate=c))
                    s.call('signal',t,c);capture(id)
                    if tracked(s):active.add(id)
                    else:active.discard(id)
                for q in inputs.ticks(raw):
                    ticks+=1
                    if not start<=q[0]<end:raise ValueError('quote outside month')
                    while nxt is not None and nxt[0]<=q[0]:dispatch(nxt);nxt=next(it,None)
                    for id in sorted(active):
                        s=scenarios[id];s.call('quote',q);capture(id)
                        if not tracked(s):active.discard(id)
                    prev=q
                if ticks!=row['rows']:raise ValueError('tick count')
                for id in scenarios:sync(id)
                while nxt is not None:dispatch(nxt);nxt=next(it,None)
                for id,s in scenarios.items():s.call('end' if i==len(manifest['months'])-1 else 'advance',end);capture(id)
                cp=json.loads(z.read(month+'/checkpoint.json'));b=scenarios['S0'].ledger
                if (b.seq,b.digest)!=(cp['ledger_seq'],cp['ledger_sha256']):raise ValueError('S0 G6 ledger parity '+month)
                if old_months[i]['month']!=month:raise ValueError('prior month identity')
                for id in ('S0','S6a','S6b'):
                    s=scenarios[id];p=old_months[i]['ledgers'][id]
                    if (s.ledger.seq,s.ledger.digest,str(s.cash))!=(p['seq'],p['sha'],p['cash']):raise ValueError('prior checkpoint mismatch '+month+' '+id)
                checkpoints.append(dict(month=month,ticks=ticks,bars=len(bars),candidate_counts=dict(counts),baseline_parity=True,
                    ledgers={id:dict(sha=s.ledger.digest,seq=s.ledger.seq,cash=str(s.cash)) for id,s in scenarios.items()}))
                run.write_json(a.output/'checkpoints.json',checkpoints)
                print(month,'S0/S6a/S6b parity PASS',dict(counts),flush=True)
        for id in ('S0','S6a','S6b'):
            if checked[id]!=old_candidates[id]:raise ValueError('prior candidate payload mismatch '+id)
    result={id:s.summary() for id,s in scenarios.items()}
    for id,s in scenarios.items():
        if getattr(s.engine,'wait',None) is not None:raise ValueError('unterminated observation '+id)
        if due_counts[id]!=result[id]['candidates']+ignored_shadow[id]:raise ValueError('candidate count mismatch '+id)
    for shadow,parent in SHADOW.items():
        if shadow in recovery:
            r=recovery[shadow]
            # Independent parent stays locked; no reset or replacement of parent cash/peak/history.
            if not locked(scenarios[parent]):raise ValueError('parent lock lost')
            if scenarios[parent].ledger.state['streak']!=r['streak']:raise ValueError('parent streak changed')
            if str(scenarios[parent].cash)!=r['balance']:raise ValueError('parent cash changed after lock')
            recovery[shadow]=dict(parent=parent,receipt=r,review=evaluate_recovery(r,result[shadow]),
                                  parent_final_ledger=scenarios[parent].ledger.digest,shadow_final_ledger=scenarios[shadow].ledger.digest)
        else:recovery[shadow]=dict(parent=parent,status='NOT_TRIGGERED')
    summary=dict(research_only=True,performance_certified=False,holdout=False,broker_verified=False,clock_certified=False,
        commit=subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(),manifest_sha=inputs.sha(inputs.MANIFEST),
        archive_sha=ARCHIVE_SHA,prior_zip_sha=PRIOR_SHA,months=len(checkpoints),ticks=sum(x['ticks'] for x in checkpoints),bars=sum(x['bars'] for x in checkpoints),
        baseline_parity=True,prior_s6_parity=True,locks=locks,recovery=recovery,ignored_shadow=dict(ignored_shadow),
        scanner_counts={id:dict(v.counts) for id,v in scan.variants.items()},scenarios=result)
    run.write_json(a.output/'summary.json',summary)
    print('GJ_REVISION '+f.encode({k:{i:v for i,v in x.items() if i!='trades'} for k,x in result.items()}),flush=True)


def main():
    p=argparse.ArgumentParser();p.add_argument('--archive',type=Path,required=True);p.add_argument('--prior',type=Path,required=True);p.add_argument('--aggregator',type=Path,required=True);p.add_argument('--output',type=Path,required=True);p.add_argument('--input-dir',type=Path)
    execute(p.parse_args())
if __name__=='__main__':main()
