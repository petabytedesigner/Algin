"""Independent evidence checks for completed S3/S12 research artifacts."""
import argparse,json
from pathlib import Path
from collections import Counter,defaultdict
from fractions import Fraction as F
from decimal import Decimal as D
from datetime import datetime,timedelta

def read(p):return json.loads(p.read_text())
def rows(p):return [json.loads(x) for x in p.read_text().splitlines()]
def ts(s):return datetime.fromisoformat(s)
def msec(t):return int((t-datetime.fromisoformat('1970-01-01T00:00:00+00:00'))/timedelta(milliseconds=1))
def verify(current,prior):
    s=read(current/'summary.json');p=read(prior/'summary.json')
    assert s['scenarios']['S0']==p['scenarios']['S0']
    months=read(current/'checkpoints.json');pm=read(prior/'checkpoints.json')
    assert len(months)==len(pm)==46 and s['baseline_parity']
    for a,b in zip(months,pm):
        assert a['month']==b['month'] and a['ticks']==b['ticks'] and a['bars']==b['bars']
        assert a['ledgers']['S0']==b['ledgers']['S0']
    assert sum(m['ticks'] for m in months)==s['ticks']==p['ticks']
    assert sum(m['bars'] for m in months)==s['bars']==p['bars']
    cand=defaultdict(dict)
    for x in rows(current/'candidates.jsonl'):
        c=x['candidate'];id=x['scenario'];key=c['setup_id']
        assert key not in cand[id];cand[id][key]=c
    old={x['candidate']['setup_id']:x['candidate'] for x in rows(prior/'candidates.jsonl') if x['scenario']=='S0'}
    assert cand['S0']==cand['S12']==old
    groups=defaultdict(lambda:defaultdict(list))
    for x in rows(current/'decisions.jsonl'):groups[x['scenario']][x['setup_id']].append(x)
    for id,r in s['scenarios'].items():
        assert len(cand[id])==len(groups[id])==r['candidates']
        assert set(cand[id])==set(groups[id])
        assert sum('net' in v for v in r['trades'].values())==r['closed']
        assert len(r['trades'])==r['entries']
        assert D('10000')+sum((D(x.get('gross','0'))-D(x['fees'])+D(x['financing']) for x in r['trades'].values()),D(0))==D(r['known_cash'])
        assert set(r['trades'])<=set(cand[id])
    waits=[]
    for key,events in groups['S12'].items():
        if events[0]['status']!='WAIT_STARTED':
            assert not any(x['status'].startswith('WAIT_') for x in events)
            continue
        assert sum(x['status']=='WAIT_STARTED' for x in events)==1
        a=events[0];st=ts(a['time']);deadline=ts(a['deadline'])
        assert deadline==ts(cand['S12'][key]['confirmation_closed_at'])+timedelta(seconds=1800)
        q=a['zero_quote'];assert 0<D(q[2])==D(q[3]) and 0<=msec(st)-q[0]<=20000
        assert st==ts(cand['S12'][key]['decision_time'])
        b=events[1];assert ts(b['time'])<=deadline
        assert b['status'] in ('WAIT_READY','WAIT_EXPIRED','WAIT_SUPERSEDED','WAIT_HALTED','WAIT_HORIZON')
        if b['status']=='WAIT_READY':
            q=b['quote'];at=ts(b['time']);assert st<at<deadline and 0<D(q[2])<D(q[3])
            assert msec(at)==q[0] and b['elapsed_ms']==msec(at)-msec(st)
            assert len(events)>=3
            status=events[2]['status'];assert not status.startswith('WAIT_')
            if status=='RESERVED_MODELED':
                assert events[2]['time']==b['time']
                q2=events[2]['causal_quote'];assert D(q2['bid'])==D(q[2]) and D(q2['ask'])==D(q[3])
                for x in events:
                    if x['status']=='ENTRY_MODELED':assert ts(x['time'])>=at+timedelta(seconds=1)
        elif b['status']=='WAIT_EXPIRED':
            assert ts(b['time'])==deadline and len(events)==2
        else:assert len(events)==2
        waits.append(dict(setup_id=key,started=a['time'],resolution=b['status'],resolution_time=b['time'],
            elapsed_ms=msec(ts(b['time']))-msec(st),terminal=events[-1]['status']))
    assert len(waits)==s['scenarios']['S12']['decisions'].get('WAIT_STARTED',0)
    armed={};matured={};counts=Counter()
    for x in rows(current/'gradual.jsonl'):
        reason=x['reason'];counts[reason]+=1;w=x['arm']
        key=(w['direction'],w['pivot_time'],w['cross_time'])
        if reason=='CROSS_ARMED':
            assert key not in armed;armed[key]=w
        else:
            assert armed.pop(key)==w
            if reason=='GRADUAL_BREAKOUT':
                b=x['snapshot'];r=F(w['atr_ref']);p=F(w['pivot'])
                assert b['atr_ref']==w['atr_ref'] and b['pivot_time']==w['pivot_time']
                assert F(b['low'])==p-r/5 and F(b['high'])==p+r/5
                assert ts(b['breakout_time'])==ts(w['cross_time'])+timedelta(minutes=15)
                assert ts(b['breakout_closed_at'])==ts(x['decision_at'])
                assert b['policy']=='algin-v2-D-R1-R4-S3'
                assert b['setup_id'] not in matured;matured[b['setup_id']]=b
    assert dict(counts)==s['gradual_counts'];assert len(armed)<=1
    for key,c in cand['S3'].items():
        if c['snapshot']['policy'].endswith('-S3'):assert c['snapshot']==matured[key]
    result=dict(baseline_parity=True,months=len(months),ticks=s['ticks'],bars=s['bars'],
      waits=waits,matured=len(matured),unmatured_horizon_arms=list(armed.values()),
      gradual_qualified=[key for key in cand['S3'] if key in matured],
      s3_full_payload_equal=cand['S3']==old,s3_new_ids=sorted(set(cand['S3'])-set(old)),s3_lost_ids=sorted(set(old)-set(cand['S3'])),
      scenario_years={id:dict(Counter(c['decision_time'][:4] for c in d.values())) for id,d in cand.items()},
      closed_by_year={id:dict(Counter(t['close'][:4] for t in q['trades'].values() if 'close' in t)) for id,q in s['scenarios'].items()})
    return result
def main():
    p=argparse.ArgumentParser();p.add_argument('current',type=Path);p.add_argument('prior',type=Path);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    result=verify(a.current,a.prior);a.output.write_text(json.dumps(result,sort_keys=True,indent=2)+'\n');print(json.dumps(result,sort_keys=True,indent=2))
if __name__=='__main__':main()
