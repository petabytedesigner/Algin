"""Build an evidence overlay; existing candidates remain immutable.
This is evidence of announced schedules, not full revision histories or trade permission.
"""
import csv,json,hashlib
from collections import Counter,defaultdict
from datetime import date,datetime,time,timedelta,timezone
from pathlib import Path
from zoneinfo import ZoneInfo
from calendar_contract import merge,window,iso,utc,known_windows

P=Path(__file__).resolve().parent
rows=[json.loads(x) for x in (P/'C2_calendar_v1.jsonl').read_text().splitlines()]
assert len(rows)==len({r['value_id'] for r in rows})==2490
checks=json.loads((P/'C3_asof_release_checks.json').read_text())
banks=json.loads((P/'C3_central_bank_sources.json').read_text())
names={'empsit':{'Nonfarm Payrolls','Average Hourly Earnings m/m','Unemployment Rate'},'cpi':{'CPI','CPI y/y','CPI m/m','Core CPI m/m','Core CPI n.s.a. m/m'},'ppi':{'PPI m/m'},'jolts':{'JOLTS Job Openings'},'pce':{'Core PCE Price Index m/m','Core PCE Price Index y/y'},'gdp':{'GDP q/q','GDP Sales q/q'},'retail':{'Retail Sales m/m','Core Retail Sales m/m'}}
events={}; conflicts=[]
def make(r,dt,clock,zone,source_day,source_url,ref,line,family,kind,additional=None):
    assert r['value_id'] not in events
    tz=ZoneInfo(zone)
    sched=datetime.combine(date.fromisoformat(dt),time.fromisoformat(clock),tz).astimezone(timezone.utc)
    # Conservative availability upper bound for dated communications, not actual observed_at.
    known=datetime.combine(date.fromisoformat(source_day)+timedelta(days=1),time.min,tz).astimezone(timezone.utc)
    assert known<sched-timedelta(minutes=10)
    canonical=iso(sched)
    if canonical in r['reference_clocks_utc']: agreement='MATCH_EXISTING_CLOCK'
    elif not r['reference_clocks_utc']: agreement='NEW_SCHEDULE_CLOCK'
    else: agreement='CONFLICT_EXISTING_CLOCK'
    evidence_id=hashlib.sha256((source_url+'|'+source_day+'|'+dt+'|'+clock+'|'+r['value_id']).encode()).hexdigest()
    e=dict(value_id=r['value_id'],event_id=r['event_id'],event=r['event'],currency=r['currency'],importance='HIGH',family=family,
        kind='tentative' if kind=='APPROXIMATE_POLICY_CLOCK' else 'scheduled',evidence_type=kind,
        scheduled_utc=canonical,known_at_utc=iso(known),known_at_basis='conservative end of dated publication day; no contemporaneous ingestion log',
        source_publication_date=source_day,source_url=source_url,source_ref=ref,source_line=line,additional_sources=additional or [],
        evidence_id=evidence_id,agreement=agreement,reference_clocks_utc=r['reference_clocks_utc'],actual_utc_certified=None,revision_history_complete=False,
        verified=agreement!='CONFLICT_EXISTING_CLOCK' and kind!='APPROXIMATE_POLICY_CLOCK',strict_permitted=False)
    events[r['value_id']]=e
    if agreement=='CONFLICT_EXISTING_CLOCK':conflicts.append(e)
for c in checks:
    if c['status']!='MATCH':continue
    if c['family'] in ('pce','gdp') and c.get('header_verified') is not True:continue
    hh,mm=map(int,c['local_clock'].split(':'))
    hh=hh%12+(12 if c['ampm']=='p.m.' else 0)
    clock=f'{hh:02}:{mm:02}'
    if c.get('zone') in ('EST','EDT'):
        local=datetime.combine(date.fromisoformat(c['target_date']),time(hh,mm),ZoneInfo('America/New_York'))
        if local.tzname()!=c['zone']:
            # Zone designation is inconsistent; do not repair silently.
            conflicts.append(dict(family=c['family'],source_url=c['url'],target_date=c['target_date'],reason='DST_LABEL_CONFLICT',stated=c['zone'],computed=local.tzname()))
            continue
    matched=[r for r in rows if r['currency']=='USD' and r['event'] in names[c['family']] and r['server_time'][:10].replace('.','-')==c['target_date']]
    assert matched
    for r in matched:make(r,c['target_date'],clock,'America/New_York',c['source_date'],c['url'],c.get('ref'),c.get('line'),c['family'],'DATED_PRIOR_RELEASE')
for b in banks:
    bank=b['bank'];zone='America/New_York' if bank=='Fed' else 'Europe/Berlin'
    if bank=='Fed':
        mapping={'Fed Interest Rate Decision':'14:00','FOMC Press Conference':'14:30'}
        extra=[b[k] for k in ('policy_url','conference_policy_url') if k in b]
    else:
        mapping={'ECB Interest Rate Decision':'14:15','ECB Deposit Facility Rate Decision':'14:15','ECB Monetary Policy Press Conference':'14:45'}
        extra=['https://www.ecb.europa.eu/press/pr/date/2022/html/ecb.pr220627~73acedf868.en.html']
    for d in b['dates']:
        for r in rows:
            if r['currency']!=('USD' if bank=='Fed' else 'EUR') or r['event'] not in mapping or r['server_time'][:10].replace('.','-')!=d:continue
            kind='APPROXIMATE_POLICY_CLOCK' if b.get('conference_approximate') and r['event']=='FOMC Press Conference' else 'INDICATIVE_ANNUAL_PLAN_PLUS_POLICY'
            make(r,d,mapping[r['event']],zone,b['source_date'],b['url'],b['ref'],None,bank,kind,extra)
all_events=list(events.values())
eligible=[e for e in all_events if e['verified']]
# This union is only published-plan evidence; NOT a completeness/clearance mask.
start,end=utc('2023-01-04T00:00:00Z'),utc('2026-10-30T00:00:00Z')
win=[]
for e in eligible:
    a,b=window(e['scheduled_utc'])
    # Verify a schedule was already available when the window starts.
    w,unknown=known_windows([e],a)
    assert not unknown and w==[(a,b)]
    if max(a,start)<min(b,end):win.append((max(a,start),min(b,end)))
union=merge(win)
assert all(a<b for a,b in union)
assert all(x[1]<y[0] for x,y in zip(union,union[1:]))
def writejson(n,x): (P/n).write_text(json.dumps(x,ensure_ascii=False,sort_keys=True,indent=2)+'\n')
(P/'C3_asof_overlay.jsonl').write_text(''.join(json.dumps(e,ensure_ascii=False,sort_keys=True)+'\n' for e in sorted(all_events,key=lambda e:e['value_id'])))
writejson('C3_asof_conflicts.json',conflicts)
with (P/'C3_published_plan_windows.csv').open('w',newline='') as f:
    w=csv.writer(f);w.writerow(['start_inclusive_utc','end_exclusive_utc','minutes','status'])
    w.writerows((iso(a),iso(b),int((b-a).total_seconds()/60),'PUBLISHED_PLAN_NOT_CLEARANCE') for a,b in union)
with (P/'C3_remaining.csv').open('w',newline='') as f:
    w=csv.writer(f);w.writerow(['value_id','event_id','event','currency','server_time','status'])
    for r in rows:
        e=events.get(r['value_id'])
        if not e or not e['verified']:w.writerow([r[k] for k in ('value_id','event_id','event','currency','server_time')]+[e['agreement'] if e and e['kind']!='tentative' else 'APPROXIMATE_CLOCK' if e else 'NO_MATCHED_ADVANCE_EVIDENCE'])
counts=dict(sorted(Counter(e['family'] for e in all_events).items()))
summary=dict(total_high=len(rows),linked_records=len(all_events),eligible_published_plan=len(eligible),not_eligible=len(rows)-len(eligible),agreement=dict(Counter(e['agreement'] for e in all_events)),evidence_type=dict(Counter(e['evidence_type'] for e in all_events)),by_family=counts,eligible_by_family=dict(Counter(e['family'] for e in eligible)),source_checks=len(checks),check_status=dict(Counter(c['status'] for c in checks)),union_intervals=len(union),union_minutes=sum(int((b-a).total_seconds()/60) for a,b in union),strict_coverage_certified_minutes=0,strict_permitted=0,full_revision_history=False,scope=[iso(start),iso(end)])
writejson('C3_asof_summary.json',summary)
print(json.dumps(summary,indent=2))
# External gaps remain a separate research overlay, not replacements for source identities.
gaps=json.loads((P/'C3_confirmed_ledger_gaps.json').read_text())
assert all(g['value_id'] is None and g['event_id'] is None for g in gaps)
union_plus=merge(union+[(g['window_start'],g['window_end_exclusive']) for g in gaps])
with (P/'C3_plan_plus_external_gap_windows.csv').open('w',newline='') as f:
    w=csv.writer(f);w.writerow(['start_inclusive_utc','end_exclusive_utc','minutes','status'])
    w.writerows((iso(a),iso(b),int((b-a).total_seconds()/60),'RESEARCH_ONLY') for a,b in union_plus)
summary.update(external_confirmed_missing_publications=len(gaps),union_plus_external_gap_intervals=len(union_plus),union_plus_external_gap_minutes=sum(int((b-a).total_seconds()/60) for a,b in union_plus))
writejson('C3_asof_summary.json',summary)
