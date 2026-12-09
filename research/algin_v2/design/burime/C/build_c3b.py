"""Research overlay only. No trading clearance, no mutation of original rows."""
import csv, json, hashlib
from collections import Counter, defaultdict
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo
from calendar_contract import merge, window, iso, utc, known_windows
P=Path(__file__).resolve().parent
def read(n): return json.loads((P/n).read_text())
def readl(n): return [json.loads(l) for l in (P/n).read_text().splitlines()]
def dump(n,x): (P/n).write_text(json.dumps(x,sort_keys=True,indent=2,ensure_ascii=False)+'\n')
def dumpl(n,x): (P/n).write_text(''.join(json.dumps(e,sort_keys=True,ensure_ascii=False)+'\n' for e in x))
rows=readl('C2_calendar_v1.jsonl')
prior=readl('C3_asof_overlay.jsonl')
old={e['value_id']:e for e in prior}
pending={r['value_id']:r for r in rows if not old.get(r['value_id'],{}).get('verified')}
assert len(rows)==2490 and len(pending)==1729
mapping={'ISM_M':{'ISM Manufacturing PMI','ISM Manufacturing Prices Paid'},'ISM_S':{'ISM Non-Manufacturing PMI','ISM Non-Manufacturing Prices Paid'},'ADP':{'ADP Nonfarm Employment Change'}}
tz=ZoneInfo('America/New_York')
checked=read('C3b_release_checks.json')
groups=defaultdict(list)
for c in checked:
    if not c.get('source_date') or not c.get('header_ref') or c['source_date']>=c['target_date']:continue
    assert c['family'] in mapping and c['clock']==('08:15' if c['family']=='ADP' else '10:00')
    groups[c['family'],c['target_date']].append(c)
new=[]; conflicts=[]
for r in pending.values():
    if r['currency']!='USD':continue
    f=next((f for f,n in mapping.items() if r['event'] in n),None)
    day=r['server_time'][:10].replace('.','-')
    candidates=groups.get((f,day),[])
    if not candidates:continue
    c=min(candidates,key=lambda x:(x['source_date'],x['url']))
    sched=iso(datetime.combine(date.fromisoformat(day),time.fromisoformat(c['clock']),tz).astimezone(timezone.utc))
    known=iso(datetime.combine(date.fromisoformat(c['source_date'])+timedelta(days=1),time.min,tz).astimezone(timezone.utc))
    if utc(known)>window(sched)[0]:continue
    agrees=sched in r['reference_clocks_utc']
    agreement='MATCH_EXISTING_CLOCK' if agrees else 'CONFLICT_EXISTING_CLOCK' if r['reference_clocks_utc'] else 'NO_EXISTING_CLOCK'
    e=dict(value_id=r['value_id'],event_id=r['event_id'],event=r['event'],currency='USD',importance='HIGH',family=f,
        kind='scheduled',evidence_type='DATED_PRIOR_RELEASE',scheduled_utc=sched,known_at_utc=known,
        known_at_basis='end of dated publication day in America/New_York; no contemporaneous ingestion log',
        source_publication_date=c['source_date'],source_url=c['url'],source_ref=c['ref'],source_line=c['line'],
        header_ref=c['header_ref'],header_line=c['header_line'],additional_sources=[x for x in candidates if x!=c],
        evidence_id=hashlib.sha256((c['url']+'|'+day+'|'+r['value_id']).encode()).hexdigest(),
        agreement=agreement,reference_clocks_utc=r['reference_clocks_utc'],actual_utc_certified=None,revision_history_complete=False,
        verified=agrees,strict_permitted=False)
    new.append(e)
    if not agrees:conflicts.append(e)
assert len({e['value_id'] for e in new})==len(new)
assert not any(old.get(e['value_id'],{}).get('verified') for e in new)
combined=old|{e['value_id']:e for e in new}
eligible=[e for e in combined.values() if e['verified']]
new_eligible=[e for e in new if e['verified']]
assert len(eligible)==761+len(new_eligible)
start,end=map(utc,read('C3_asof_summary.json')['scope'])
def windows(ee):
    result=[]
    for e in ee:
        a,b=window(e['scheduled_utc'])
        w,u=known_windows([e],a)
        assert not u and w==[(a,b)]
        if max(a,start)<min(b,end):result.append((max(a,start),min(b,end)))
    return merge(result)
def writewin(n,win):
    with (P/n).open('w',newline='') as f:
        w=csv.writer(f);w.writerow(['start_inclusive_utc','end_exclusive_utc','minutes','status'])
        w.writerows((iso(a),iso(b),int((b-a).total_seconds()/60),'RESEARCH_ONLY_NOT_CLEARANCE') for a,b in win)
def minutes(win):return sum(int((b-a).total_seconds()/60) for a,b in win)
union=windows(eligible)
ext=read('C3_confirmed_ledger_gaps.json')
# Separate proven public release that conflicts in date with two existing identities.
c=groups['ISM_S','2025-10-03'][0]
date_conflict=[r for r in rows if r['event'] in mapping['ISM_S'] and r['server_time'].startswith('2025.10.05')]
assert {r['value_id'] for r in date_conflict}=={'274275','274278'}
assert not any(r['event'] in mapping['ISM_S'] and r['server_time'].startswith('2025.10.03') for r in rows)
external=dict(external_research_id='ISM-SERVICES-2025-10-03',value_id=None,event_id=None,currency='USD',
    event='ISM Services PMI and Prices Paid',scheduled_utc='2025-10-03T14:00:00Z',
    known_at_utc_upper_bound='2025-09-05T04:00:00Z',source_publication_date=c['source_date'],
    prior_source_url=c['url'],prior_ref=c['ref'],prior_line=c['line'],header_ref=c['header_ref'],
    publication_source_url='https://www.prnewswire.com/news-releases/services-pmi-at-50-september-2025-ism-services-pmi-report-302574151.html',
    publication_ref='turn399042044view0',publication_lines=[457,466,467,471],
    window_start='2025-10-03T13:50:00Z',window_end_exclusive='2025-10-03T14:10:00Z',
    ledger_status='DATE_CONFLICT_NOT_IDENTITY_CERTIFIED',conflicting_value_ids=sorted(r['value_id'] for r in date_conflict),
    original_server_date='2025-10-05',strict_permitted=False)
ext_plus=ext+[external]
with (P/'C3b_remaining.csv').open('w',newline='') as f:
    w=csv.writer(f);w.writerow(['value_id','event_id','event','currency','server_time','status'])
    remaining=[]
    for r in rows:
        e=combined.get(r['value_id'])
        if e and e['verified']:continue
        status='DATE_CONFLICT' if r['value_id'] in external['conflicting_value_ids'] else 'APPROXIMATE_CLOCK' if e and e['kind']=='tentative' else e['agreement'] if e else 'NO_MATCHED_ADVANCE_EVIDENCE'
        remaining.append((r,status))
        w.writerow([r[k] for k in ('value_id','event_id','event','currency','server_time')]+[status])
assert len(remaining)+len(eligible)==2490
union_plus=merge(union+[(g['window_start'],g['window_end_exclusive']) for g in ext_plus])
dumpl('C3b_new_overlay.jsonl',new)
dumpl('C3b_combined_overlay.jsonl',list(combined.values()))
dump('C3b_conflicts.json',conflicts+[external])
dump('C3b_external_release_gaps.json',ext_plus)
writewin('C3b_published_plan_windows.csv',union)
writewin('C3b_plan_plus_external_windows.csv',union_plus)
summary=dict(total_high=2490,prior_eligible=761,new_linked=len(new),new_eligible=len(new_eligible),new_by_family=dict(Counter(e['family'] for e in new_eligible)),new_agreement=dict(Counter(e['agreement'] for e in new)),total_eligible=len(eligible),remaining=len(remaining),remaining_by_family=dict(Counter(r['event'] for r,s in remaining)),remaining_by_status=dict(Counter(s for r,s in remaining)),union_intervals=len(union),union_minutes=minutes(union),union_plus_external_intervals=len(union_plus),union_plus_external_minutes=minutes(union_plus),external_missing_gdp=2,external_date_conflict_publications=1,strict_certified_minutes=0,strict_permitted=0,revision_history_complete=False,unknown_minutes=2008800,excluded_minutes=7200)
dump('C3b_summary.json',summary)
print(json.dumps(summary,indent=2))
