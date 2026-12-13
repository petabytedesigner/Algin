"""Independent GJ revision evidence reconciliation, no market/broker access."""
import argparse,json,hashlib
from collections import defaultdict,Counter
from datetime import datetime,timedelta,time,timezone
from zoneinfo import ZoneInfo
from decimal import Decimal as D
from pathlib import Path
from zipfile import ZipFile

EXPECTED_CURRENT='2deb2098b14cb8cf34e033ddbc54c0e5d1da27227a487bc1956c015fcd1d9512'
EXPECTED_PRIOR='38f5a730f7082c249dfffa64f42dc9fa9ebbb0183a6c012f7faf8d178524803f'
SAME=('S0','S6a','S6b')
SHADOW={'S0_SHADOW':'S0','R4_SHADOW':'R4'}
STABLE={'R5','R4','R4C1','R4C2','R4_SHADOW'}
IDS=set(SAME)|{'R1','R3','R5','R4','R4C1','R4C2'}|set(SHADOW)

def check(x,message):
    if not x:raise ValueError(message)
def dt(s):return datetime.fromisoformat(s.replace('Z','+00:00'))
def ms(t):return int((t-datetime(1970,1,1,tzinfo=timezone.utc))//timedelta(milliseconds=1))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def session(when):
    t=dt(when);ny=t.astimezone(ZoneInfo('America/New_York'))
    if ny.weekday()==5 or ny.weekday()==6 and ny.time()<time(17) or ny.weekday()==4 and ny.time()>=time(17):return 'WEEKLY_CLOSED_MODEL'
    for label,zone,a,b in [('London','Europe/London',8,17),('New York','America/New_York',8,17),('Asia','Asia/Tokyo',9,18)]:
        if time(a)<=t.astimezone(ZoneInfo(zone)).time()<time(b):return label
    return 'OUTSIDE_SESSION_MODEL' 
def load(p):
    with ZipFile(p) as z:
        s=json.loads(z.read('summary.json'));c=json.loads(z.read('checkpoints.json'))
        candidates=defaultdict(dict);events=defaultdict(lambda:defaultdict(list))
        for x in map(json.loads,z.read('candidates.jsonl').splitlines()):
            v=x['candidate'];i=x['scenario'];k=v['setup_id'];check(k not in candidates[i],'duplicate candidate')
            candidates[i][k]=v
        for x in map(json.loads,z.read('decisions.jsonl').splitlines()):events[x['scenario']][x['setup_id']].append(x)
    return s,c,candidates,events

def metrics(ts):
    ts=[t for t in ts if 'net' in t];n=len(ts);nets=[D(t['net']) for t in ts]
    total=lambda k:sum((D(t[k]) for t in ts),D(0))
    gains=sum((x for x in nets if x>0),D(0));losses=-sum((x for x in nets if x<0),D(0))
    return dict(n=n,wins=sum(x>0 for x in nets),losses=sum(x<0 for x in nets),net=str(sum(nets,D(0))),net_R=str(total('net_R')),
                profit_factor=str(gains/losses) if losses else None,expectancy=str(sum(nets,D(0))/n) if n else None,
                fees=str(total('fees')),financing=str(total('financing')),mean_MFE=str(total('mfe')/n) if n else None,
                mean_MAE=str(total('mae')/n) if n else None)

def verify_wait(c,rows):
    # Graceful non-observation cases use the unchanged baseline.
    statuses=[r['status'] for r in rows]
    if statuses[0]!='WAIT_STARTED':
        check(not any(x.startswith('WAIT_') for x in statuses),'wait without start');return None
    check(statuses.count('WAIT_STARTED')==1,'duplicate start')
    start=dt(rows[0]['time']);deadline=dt(rows[0]['deadline']);first=None;last=None;completed=False
    check(start==dt(c['decision_time']) and deadline==dt(c['confirmation_closed_at'])+timedelta(seconds=1800),'deadline')
    zero=rows[0]['zero_quote'];check(D(zero[2])==D(zero[3])>0 and 0<=ms(start)-zero[0]<=20000,'causal initial zero')
    for r in rows[1:]:
        status=r['status'];t=dt(r['time']);check(t>=start,'time regression')
        if not status.startswith('WAIT_'):
            check(completed,'planner before readiness');continue
        check(not completed,'second observation after readiness')
        if status in ('WAIT_EXPIRED','WAIT_HALTED','WAIT_HORIZON','WAIT_SUPERSEDED','WAIT_SPREAD_TOO_WIDE'):
            check(t<=deadline and r is rows[-1],'nonterminal wait');continue
        q=r['quote'];check(start<t<deadline and ms(t)==q[0],'observation time')
        b,a=D(q[2]),D(q[3]);check(0<b<=a,'invalid quote')
        if status=='WAIT_POSITIVE_OBSERVED':
            check(first is None and 0<(a-b)/D('.0001')<=D('2.5'),'bad readiness start');first=q[0];last=q[0]
        elif status=='WAIT_RESET_ZERO':
            check(first is not None and b==a and r['first_positive']==first,'invalid zero reset');first=last=None
        elif status=='WAIT_RESET_GAP':
            check(first is not None and q[0]-r['last_positive']>20000 and b<a,'invalid gap reset');first=last=None
        elif status=='WAIT_STABLE_OBSERVED':
            check(first==r['first_positive'] and q[0]-first>=1000 and q[0]-first==r['elapsed_ms'] and 0<(a-b)/D('.0001')<=D('2.5'),'stable readiness')
            completed=True
        else:raise ValueError('unexpected wait '+status)
    check(statuses.count('RESERVED_MODELED')<=1 and statuses.count('ENTRY_MODELED')<=1,'retry/duplicate entry')
    if completed:
        check(statuses[-1]!='WAIT_STABLE_OBSERVED','unresolved readiness')
        if 'RESERVED_MODELED' in statuses:
            ready=rows[statuses.index('WAIT_STABLE_OBSERVED')];res=rows[statuses.index('RESERVED_MODELED')]
            check(ready['time']==res['time'] and D(ready['quote'][2])==D(res['causal_quote']['bid']) and D(ready['quote'][3])==D(res['causal_quote']['ask']),'reservation quote mismatch')
            if 'ENTRY_MODELED' in statuses:check(dt(rows[statuses.index('ENTRY_MODELED')]['time'])>=dt(res['time'])+timedelta(seconds=1),'fill latency')
    else:check(statuses[-1] in ('WAIT_EXPIRED','WAIT_HALTED','WAIT_HORIZON','WAIT_SUPERSEDED','WAIT_SPREAD_TOO_WIDE'),'unterminated wait')
    return dict(setup_id=c['setup_id'],start=rows[0]['time'],terminal=statuses[-1],readiness=completed,status_counts=dict(Counter(statuses)))

def verify(current,prior):
    check(sha(current)==EXPECTED_CURRENT,'current SHA');check(sha(prior)==EXPECTED_PRIOR,'prior SHA');s,c,cs,ev=load(current);p,pc,pcs,_=load(prior)
    check(s['research_only'] and not any(s[k] for k in ('holdout','performance_certified','broker_verified','clock_certified')),'research boundary')
    for k in ('manifest_sha','archive_sha','ticks','bars','months'):check(s[k]==p[k],k)
    check(len(c)==len(pc)==46 and s['baseline_parity'] and s['prior_s6_parity'],'checkpoint counts')
    check(sum(v['ticks'] for v in c)==s['ticks'] and sum(v['bars'] for v in c)==s['bars'],'raw totals')
    for a,b in zip(c,pc):
        check(all(a[k]==b[k] for k in ('month','ticks','bars')) and a['baseline_parity'],'month parity')
        for id in SAME:check(a['ledgers'][id]==b['ledgers'][id],'ledger '+id)
    check(set(s['scenarios'])==IDS,'scenario set')
    for id in SAME:check(cs[id]==pcs[id] and s['scenarios'][id]==p['scenarios'][id],id+' full parity')
    check(cs['S0']==cs['R5'],'R5 candidates')
    check(cs['R3']==cs['R4']==cs['R4C1']==cs['R4C2'],'fixed candidates')
    out={};waits={}
    for id,r in s['scenarios'].items():
        check(set(cs[id])==set(ev[id]) and len(cs[id])==r['candidates'],'count '+id)
        check(Counter(x['status'] for rows in ev[id].values() for x in rows)==r['decisions'],'decision counts '+id)
        ts=list(r['trades'].values());closed=[t for t in ts if 'net' in t];m=metrics(ts)
        check(set(r['trades'])<=set(cs[id]) and len(ts)==r['entries'] and len(closed)==r['closed'],'trade counts '+id)
        check(D('10000')+sum((D(t.get('gross','0'))-D(t['fees'])+D(t['financing']) for t in ts),D(0))==D(r['known_cash']),'cash '+id)
        check(D(m['net'])==D(r['net_closed']) and (m['wins'],m['losses'])==(r['wins'],r['losses']),'net '+id)
        for t in closed:check(D(t['gross'])-D(t['fees'])+D(t['financing'])==D(t['net']),'net trade')
        if r['final_nav'] is None:check(r['halt'] is not None or len(ts)>len(closed),'unknown NAV unexplained')
        else:check(D(r['final_nav'])==D(r['known_cash']) and r['halt'] is None and len(ts)==len(closed),'final NAV')
        groups=defaultdict(list);years=defaultdict(list)
        for t in closed:
            op,cl=t['open'][:4],t['close'][:4]
            groups['CROSS_PERIOD' if (op<'2025')!=(cl<'2025') else ('2023-24' if op<'2025' else '2025-26')].append(t)
            years[op if op==cl else 'CROSS_YEAR'].append(t)
        check(sum(len(v) for v in groups.values())==r['closed'],'period counts')
        out[id]=dict(candidates=r['candidates'],entries=r['entries'],metrics=m,final_nav=r['final_nav'],known_cash=r['known_cash'],
            halt=r['halt'],observed_dd_pct=r['observed_drawdown_pct'],unknown_nav_events=r['unknown_nav_events'],
            entry_year=dict(Counter(t['open'][:4] for t in ts)),year={k:metrics(years[k]) for k in ('2023','2024','2025','2026','CROSS_YEAR')},
            period={k:metrics(groups[k]) for k in ('2023-24','2025-26','CROSS_PERIOD')},
            first_reason=dict(Counter(v[0]['status'] for v in ev[id].values())),terminal=dict(Counter(v[-1]['status'] for v in ev[id].values())),
            candidate_grade=dict(Counter(v['grade'] for v in cs[id].values())),candidate_year=dict(Counter(v['decision_time'][:4] for v in cs[id].values())),
            matched_S0=len(set(cs[id])&set(cs['S0'])),new_ids_vs_S0=len(set(cs[id])-set(cs['S0'])),
            inference='INSUFFICIENT_LT_30' if len(closed)<30 else 'NO_INDEPENDENT_HOLDOUT')
        dimensions={'grade':lambda c:c['grade'],'direction':lambda c:c['direction'],
                    'structure':lambda c:c['snapshot']['classification'],'signal_session':lambda c:session(c['decision_time'])}
        strata={}
        for d,fn in dimensions.items():
            groups=defaultdict(list);ct=Counter()
            for k,candidate in cs[id].items():
                label=fn(candidate);ct[label]+=1
                if k in r['trades']:groups[label].append(r['trades'][k])
            strata[d]={label:dict(candidates=ct[label],metrics=metrics(groups[label])) for label in sorted(ct)}
        out[id]['strata']=strata
        if id in STABLE:waits[id]=[w for k,v in ev[id].items() if (w:=verify_wait(cs[id][k],v)) is not None]
        if id in s['locks']:
            locked=s['locks'][id];when=dt(locked['observed_at'])
            check(locked['streak']>=3 and not locked['authorization'] and not locked['can_rearm'],'lock receipt')
            check(all(dt(t['open'])<=when for t in ts),'entry after lock '+id)
    for shadow,parent in SHADOW.items():
        r=s['recovery'][shadow]
        if r.get('status')=='NOT_TRIGGERED':check(not cs[shadow],'shadow before lock');continue
        lk=r['receipt'];when=dt(lk['observed_at']);check(r['parent']==parent and lk==s['locks'][parent],'receipt binding')
        expected={k:v for k,v in cs[parent].items() if dt(v['decision_time'])>when} if lk['status']=='SHADOW_VALIDATION_ONLY' else {}
        check(cs[shadow]==expected,'shadow selection')
        check(s['scenarios'][parent]['known_cash']==lk['balance'] and s['scenarios'][parent]['closed']==lk['closed_count'],'parent mutation')
        check(not r['review']['authorization'] and not r['review']['can_rearm'] and not r['review']['independent_holdout'] and not r['review']['verified_provenance'],'shadow authorization')
        check(r['parent_final_ledger']==s['scenarios'][parent]['ledger_sha256'] and r['shadow_final_ledger']==s['scenarios'][shadow]['ledger_sha256'],'ledger binding')
    boundary_diffs={}
    for i,j in [('S0','R1'),('S6b','R3')]:
        before,after=cs[i],cs[j]
        changed=[]
        for k in sorted(after.keys()):
            a=after[k];b=before.get(k)
            if a==b:continue
            candle=a['confirmation']
            from fractions import Fraction as F
            ratio=abs(F(candle['close'])-F(candle['open']))/(F(candle['high'])-F(candle['low']))
            changed.append(dict(id=k,time=a['decision_time'],exact_body_ratio=str(ratio),
                                old_quality=None if b is None else b['metrics']['candle_quality'],
                                new_quality=a['metrics']['candle_quality'],old_grade=None if b is None else b['grade'],
                                new_grade=a['grade'],terminal=ev[j][k][-1]['status']))
        boundary_diffs[i+'_'+j]=dict(new=len(after.keys()-before.keys()),lost=len(before.keys()-after.keys()),changed=changed,
                                     trade_payload_equal=s['scenarios'][i]['trades']==s['scenarios'][j]['trades'])
    with ZipFile(current) as z:members={k:hashlib.sha256(z.read(k)).hexdigest() for k in sorted(z.namelist())}
    return dict(outcome='INSUFFICIENT_EVIDENCE_NO_GO',member_sha256=members,boundary_diffs=boundary_diffs,artifact_sha256=sha(current),prior_sha256=sha(prior),commit=s['commit'],
                ticks=s['ticks'],bars=s['bars'],months=s['months'],parity=['S0','S6a','S6b'],scenarios=out,waits=waits,locks=s['locks'],
                recovery=s['recovery'],scanner_counts=s['scanner_counts'],holdout=False)

def main():
    p=argparse.ArgumentParser();p.add_argument('current',type=Path);p.add_argument('prior',type=Path);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    result=verify(a.current,a.prior);scenarios=result.pop('scenarios')
    lines=['{']+[json.dumps(k)+': '+json.dumps(v,sort_keys=True,separators=(',',':'))+',' for k,v in sorted(result.items())]
    lines+=['"scenarios": {']+[json.dumps(k)+': '+json.dumps(v,sort_keys=True,separators=(',',':'))+(',' if i<len(scenarios)-1 else '') for i,(k,v) in enumerate(sorted(scenarios.items()))]+['}','}']
    a.output.write_text('\n'.join(lines)+'\n',encoding='utf-8')
    result['scenarios']=scenarios
    print('GJ revision verified',result['months'],'months',len(result['scenarios']),'scenarios',result['outcome'])
if __name__=='__main__':main()
