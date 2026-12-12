"""Replay S0, S3 and S12 in one pass of verified historic tick source."""
import argparse,json,tempfile,zipfile,subprocess
from pathlib import Path
from collections import Counter
from research.algin_v2.g_work import inputs,run
from research.algin_v2.e_work import policy as e
from research.algin_v2.f_work import model as f
from .variant_study import ARCHIVE_SHA
from .followup import FollowScanner,scenario,tracked

def execute(a):
    inputs.checked(a.archive,ARCHIVE_SHA);manifest=inputs.load_manifest()
    a.output.mkdir(parents=True,exist_ok=False);windows=run.load_windows()
    out=a.output/'decisions.jsonl';candidates=a.output/'candidates.jsonl';gradual=a.output/'gradual.jsonl'
    def append(path,x):
        with path.open('a') as h:h.write(f.encode(x)+'\n')
    scan=FollowScanner(inputs.sha(inputs.MANIFEST),lambda x:append(gradual,x))
    scenarios={id:scenario(id,windows,out) for id in ('S0','S3','S12')};checkpoints=[]
    with zipfile.ZipFile(a.archive) as z:
        for i,row in enumerate(manifest['months']):
            month=row['month'];start=inputs.month_boundary(month);end=inputs.month_boundary(inputs.following(month))
            with tempfile.TemporaryDirectory() as tmp:
                raw,bars=inputs.prepare_month(row,Path(tmp),a.aggregator.resolve(),a.input_dir)
                due=[];base=[];counts=Counter()
                for bar in bars:
                    b,v=scan.feed(bar)
                    for id,c in (('S0',b),('S3',v),('S12',b)):
                        if c is None:continue
                        t=inputs.millis(e.utc(c['decision_time']))
                        if not start<t<=end:raise ValueError('outside month')
                        due.append((t,id,c));counts[id]+=1
                        append(candidates,dict(scenario=id,candidate=c))
                        if id=='S0':base.append(c)
                archived=[x['candidate'] for x in map(json.loads,z.read(month+'/decisions.jsonl').splitlines()) if x['kind']=='CANDIDATE']
                if base!=archived:raise ValueError('S0 candidate parity '+month)
                due.sort(key=lambda x:(x[0],x[1]));it=iter(due);nxt=next(it,None);prev=None;ticks=0
                if i==0:
                    for s in scenarios.values():s.call('start',start,'10000')
                active={id for id,s in scenarios.items() if tracked(s)}
                def sync(s):
                    if prev is not None and (s.engine.last_quote is None or tuple(prev[:2])>tuple(s.engine.last_quote[:2])):s.call('quote',prev)
                def dispatch(item):
                    t,id,c=item;s=scenarios[id];sync(s);s.call('signal',t,c)
                    if tracked(s):active.add(id)
                    else:active.discard(id)
                for q in inputs.ticks(raw):
                    ticks+=1
                    if not start<=q[0]<end:raise ValueError('quote outside month')
                    while nxt is not None and nxt[0]<=q[0]:dispatch(nxt);nxt=next(it,None)
                    for id in tuple(active):
                        s=scenarios[id];s.call('quote',q)
                        if not tracked(s):active.discard(id)
                    prev=q
                if ticks!=row['rows']:raise ValueError('tick count')
                for s in scenarios.values():sync(s)
                while nxt is not None:dispatch(nxt);nxt=next(it,None)
                for s in scenarios.values():s.call('end' if i==len(manifest['months'])-1 else 'advance',end)
                cp=json.loads(z.read(month+'/checkpoint.json'));b=scenarios['S0'].ledger
                if (b.seq,b.digest)!=(cp['ledger_seq'],cp['ledger_sha256']):raise ValueError('S0 ledger parity '+month)
                checkpoints.append(dict(month=month,ticks=ticks,bars=len(bars),candidate_counts=dict(counts),baseline_parity=True,
                    ledgers={id:dict(sha=s.ledger.digest,seq=s.ledger.seq,cash=str(s.cash)) for id,s in scenarios.items()}))
                run.write_json(a.output/'checkpoints.json',checkpoints)
                print(month,'parity PASS',dict(counts),flush=True)
    if scenarios['S12'].engine.wait is not None:raise ValueError('unterminated wait')
    summary=dict(research_only=True,performance_certified=False,holdout=False,
        commit=subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(),manifest_sha=inputs.sha(inputs.MANIFEST),
        archive_sha=ARCHIVE_SHA,months=len(checkpoints),ticks=sum(x['ticks'] for x in checkpoints),bars=sum(x['bars'] for x in checkpoints),
        baseline_parity=True,gradual_counts=dict(scan.counts),scanner_counts=dict(scan.variant.counts),
        scenarios={id:s.summary() for id,s in scenarios.items()})
    run.write_json(a.output/'summary.json',summary)
    print('GJ3_FOLLOWUP '+f.encode({k:v for k,v in summary.items() if k!='scenarios'}),flush=True)
    print(f.encode({k:{i:v for i,v in x.items() if i!='trades'} for k,x in summary['scenarios'].items()}),flush=True)
def main():
    p=argparse.ArgumentParser();p.add_argument('--archive',type=Path,required=True);p.add_argument('--aggregator',type=Path,required=True);p.add_argument('--output',type=Path,required=True);p.add_argument('--input-dir',type=Path)
    execute(p.parse_args())
if __name__=='__main__':main()
