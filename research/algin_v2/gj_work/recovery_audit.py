"""Read-only chronology of GJ research ledgers. Does not change risk state."""
import argparse,json
from collections import Counter,defaultdict
from datetime import datetime
from decimal import Decimal as D
from pathlib import Path

def ts(s):return datetime.fromisoformat(s)
def audit(summary,decisions,horizon):
    by=defaultdict(lambda:defaultdict(list))
    for x in decisions:
        by[x['scenario']][x['setup_id']].append(x)
    portfolios={};episodes={}
    for id,s in summary['scenarios'].items():
        closed=sorted(((k,v) for k,v in s['trades'].items() if 'close' in v),key=lambda x:ts(x[1]['close']))
        streak=0;lock=None;timeline=[]
        for key,t in closed:
            net=D(t['net']);streak=streak+1 if net<0 else 0 if net>0 else streak
            timeline.append(dict(setup_id=key,closed_at=t['close'],net=t['net'],net_R=t['net_R'],streak=streak))
            if streak>=3 and lock is None:lock=ts(t['close'])
        if id.startswith('S11_'):
            episodes[id]=dict(closes=timeline,decisions=s['decisions'],independent=True)
            continue
        groups=by[id];post={}
        if len(groups)!=s['candidates']:raise ValueError(f'{id}: decision candidate reconciliation')
        for key,events in groups.items():
            times=[ts(x['time']) for x in events]
            if times!=sorted(times):raise ValueError('time regression')
            if lock and times[0]>lock:
                post[key]=dict(first=events[0]['status'],last=events[-1]['status'],time=events[0]['time'])
                if any(x['status']=='ENTRY_MODELED' for x in events):raise ValueError('entry after lock')
        portfolios[id]=dict(streak=streak,lock_at=None if lock is None else lock.isoformat(),
            lock_duration_seconds=None if lock is None else str(D(str((horizon-lock).total_seconds()))),
            closed=timeline,post_lock_candidates=len(post),post_lock_terminal=dict(Counter(x['last'] for x in post.values())),
            post_lock_detail=post,automatic_reset=False)
    return dict(horizon=horizon.isoformat(),portfolios=portfolios,independent_episodes=episodes,
                risk_policy_threshold=3,scope='HISTORICAL_RESEARCH_ONLY_NO_RESET')
def main():
    p=argparse.ArgumentParser();p.add_argument('artifact',type=Path);p.add_argument('--output',type=Path,required=True)
    p.add_argument('--horizon',default='2026-10-31T22:00:00+00:00');a=p.parse_args()
    s=json.loads((a.artifact/'summary.json').read_text());decisions=map(json.loads,(a.artifact/'decisions.jsonl').read_text().splitlines())
    out=audit(s,decisions,ts(a.horizon))
    a.output.write_text(json.dumps(out,sort_keys=True,indent=2)+'\n')
if __name__=='__main__':main()
