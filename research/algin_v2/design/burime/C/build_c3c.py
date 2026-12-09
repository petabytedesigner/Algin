"""Offline research overlay. Original ledger supplied separately; no broker or repository access."""
import csv, json, hashlib, sys
from collections import Counter
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo
from calendar_contract import merge, window, iso, utc, known_windows
P=Path(__file__).resolve().parent
def read(n): return json.loads((P/n).read_text())
def readl(n): return [json.loads(l) for l in (P/n).read_text().splitlines()]
def dump(n,x): (P/n).write_text(json.dumps(x,sort_keys=True,indent=2,ensure_ascii=False)+'\n')
def dumpl(n,x): (P/n).write_text(''.join(json.dumps(e,sort_keys=True,ensure_ascii=False)+'\n' for e in x))
ledger=Path(sys.argv[1])
assert hashlib.sha256(ledger.read_bytes()).hexdigest()=='839beedfcdeb39a1b086de38352dc0101b054694710241229e3e30f19402b7f8'
original=[json.loads(l) for l in ledger.read_text().splitlines()]
assert len(original)==26518
rows=readl('C2_calendar_v1.jsonl')
prior={e['value_id']:e for e in readl('C3b_combined_overlay.jsonl')}
pending={r['value_id']:r for r in rows if not prior.get(r['value_id'],{}).get('verified')}
assert len(rows)==2490 and len(pending)==1512
mapping={'M':'S&P Global Manufacturing PMI','S':'S&P Global Services PMI'}
tz=ZoneInfo('America/New_York')
def day(r):return r['server_time'][:10].replace('.','-')
def at(d,c):return d+'T'+c+':00Z'
def embargo(d,c):return iso(datetime.combine(date.fromisoformat(d),time.fromisoformat(c),tz).astimezone(timezone.utc))
def month_after(y,m):return date(y+int(m==12),m%12+1,1)
new=[]; plans=[]; flashplans=[]
bulletins=read('C3c_pmi_bulletins.json')
assert len(bulletins)==40 and len({(b['issue_year'],b['issue_month']) for b in bulletins})==40
for b in bulletins:
    known=iso(datetime.combine(month_after(b['issue_year'],b['issue_month']),time(12),timezone.utc))
    for q in b['entries']:
        sched=at(q['date'],q['utc_clock'])
        assert sched==embargo(q['date'],q['local_clock'])
        evidence=dict(issue_month=b['month'],issue_year=b['issue_year'],source_url=b['url'],source_ref=q['ref'],source_line=q['line'],pdf_page=q['pdf_page'],calendar_update=b['calendar_update'],scheduled_utc=sched,known_at_utc_upper_bound=known,family=q['family'])
        if q['family']=='FLASH':
            flashplans.append(evidence);continue
        assert date.fromisoformat(q['date']).replace(day=1)==month_after(b['issue_year'],b['issue_month'])
        plans.append(evidence)
        matches=[r for r in pending.values() if r['currency']=='USD' and r['event']==mapping[q['family']] and day(r)==q['date']]
        for r in matches:
            agrees=sched in r['reference_clocks_utc']
            timely=utc(known)<=window(sched)[0]
            e=dict(value_id=r['value_id'],event_id=r['event_id'],event=r['event'],currency='USD',importance='HIGH',family='SP_PMI_'+q['family'],kind='scheduled',evidence_type='DATED_ISSUE_MONTH_PLAN',scheduled_utc=sched,known_at_utc=known,known_at_basis='conditional upper bound from labeled issue month, start of next month 12:00 UTC (UTC-12); original issue label is not independent timestamp or ingestion log',source_publication_date=None,source_publication_month=b['month'],source_url=b['url'],source_ref=q['ref'],source_line=q['line'],pdf_page=q['pdf_page'],calendar_update=b['calendar_update'],evidence_id=hashlib.sha256((b['url']+'|'+q['date']+'|'+r['value_id']).encode()).hexdigest(),agreement='MATCH_EXISTING_CLOCK' if agrees else 'CONFLICT_EXISTING_CLOCK',reference_clocks_utc=r['reference_clocks_utc'],actual_utc_certified=None,revision_history_complete=False,verified=agrees and timely,strict_permitted=False)
            new.append(e)
assert len(plans)==80 and len(flashplans)==40
assert len(new)==len({e['value_id'] for e in new})
combined=prior|{e['value_id']:e for e in new}
eligible=[e for e in combined.values() if e['verified']]
new_eligible=[e for e in new if e['verified']]
assert len(eligible)==978+len(new_eligible)
# Retrospective notices remain separate from pre-event schedule evidence.
claims=[]; claimrows={r['value_id']:r for r in rows if r['event']=='Initial Jobless Claims'}
for q in read('C3c_dol_release_checks.json'):
    r=claimrows[q['value_id']]
    assert q['header_verified'] and q['header_date']==q['date']==day(r)
    clock=embargo(q['date'],'08:30')
    claims.append(dict(**q,event_id=r['event_id'],embargo_utc=clock,clock_agreement=clock in r['reference_clocks_utc'],reference_clocks_utc=r['reference_clocks_utc'],evidence_type='RETROSPECTIVE_EMBARGO_HEADER',known_at_utc=None,actual_utc_certified=None,strict_permitted=False))
assert len(claims)==len(claimrows)==193
shutdown=[(date(2025,10,2)+timedelta(days=i*7)).isoformat() for i in range(7)]
assert not any(r['source_currency']=='USD' and r['event_name']=='Initial Jobless Claims' and day(r) in shutdown for r in original)
pmirows=[r for r in original if r['source_currency']=='USD' and 'S&P Global' in r['event_name'] and 'PMI' in r['event_name']]
flashgaps=[]
for q in read('C3c_flash_publications.json'):
    assert q['verified'] and q['date'].startswith(q['target'])
    assert not any(day(r)==q['date'] for r in pmirows)
    clock=at(q['date'],q['utc_clock'])
    assert clock==embargo(q['date'],'09:45')
    a,b=window(clock)
    flashgaps.append(dict(**q,external_research_id='SP-FLASH-US-'+q['date'],value_id=None,event_id=None,ledger_matches=0,expected_family_labels=list(mapping.values()),embargo_utc=clock,known_at_utc=None,actual_utc_certified=None,window_start=iso(a),window_end_exclusive=iso(b),strict_permitted=False,status='RETROSPECTIVE_PUBLICATION_ABSENT_FROM_LEDGER'))
assert len({q['date'] for q in flashgaps})==len(flashgaps)
flashgaps.sort(key=lambda x:x['date'])
cancellations=[dict(family='DOL',dates=shutdown,ledger_matches=0,notification_date='2025-10-01',notice_refs=['turn388772286search34','turn388772286search35'],notice_url='https://www.dol.gov/agencies/eta/advisories/ten-02-25',retrospective_ref='turn321371492search17',status='NO_WEEKLY_RELEASE_DURING_SHUTDOWN',strict_permitted=False),dict(family='EIA',notice_date='2023-10-19',notice_url='https://www.eia.gov/pressroom/releases/press545.php',notice_ref='turn677435121search2',cancelled_date='2023-11-08',cancelled_value_id='186909',rescheduled_date='2023-11-15',existing_value_id='187093',status='PREANNOUNCED_DATE_CHANGE_CLOCK_UNCERTIFIED',strict_permitted=False)]
with (P/'C3c_remaining.csv').open('w',newline='') as f:
    oldremaining=list(csv.DictReader((P/'C3b_remaining.csv').open()))
    remain=[r for r in oldremaining if not combined.get(r['value_id'],{}).get('verified')]
    for r in remain:
        if r['value_id'] in claimrows:r['status']='RETROSPECTIVE_EMBARGO_ONLY'
        elif r['value_id']=='186909':r['status']='PREANNOUNCED_CANCEL_DATE_ONLY'
        elif r['value_id']=='187093':r['status']='PREANNOUNCED_RESCHEDULE_DATE_ONLY'
        elif r['value_id'] in {e['value_id'] for e in new}:r['status']='PMI_PLAN_CONFLICT_OR_LATE_BOUND'
    w=csv.DictWriter(f,fieldnames=list(oldremaining[0]));w.writeheader();w.writerows(remain)
assert len(remain)+len(eligible)==2490
start,end=map(utc,read('C3_asof_summary.json')['scope'])
def intervals(ee):
    result=[]
    for e in ee:
        a,b=window(e['scheduled_utc'])
        w,u=known_windows([e],a)
        assert not u and w==[(a,b)]
        if max(a,start)<min(b,end):result.append((max(a,start),min(b,end)))
    return merge(result)
def minutes(w):return sum(int((b-a).total_seconds()/60) for a,b in w)
def writewin(n,win):
    with (P/n).open('w',newline='') as f:
        w=csv.writer(f);w.writerow(['start_inclusive_utc','end_exclusive_utc','minutes','status'])
        w.writerows((iso(a),iso(b),int((b-a).total_seconds()/60),'RESEARCH_ONLY_NOT_CLEARANCE') for a,b in win)
union=intervals(eligible)
extra=read('C3b_external_release_gaps.json')
unionplus=merge(union+[(e['window_start'],e['window_end_exclusive']) for e in extra])
# Retrospective windows explicitly not incorporated into advance-plan union.
retro=merge([(e['window_start'],e['window_end_exclusive']) for e in flashgaps])
dumpl('C3c_new_overlay.jsonl',new);dumpl('C3c_combined_overlay.jsonl',list(combined.values()))
dumpl('C3c_dol_retrospective.jsonl',claims)
dump('C3c_flash_external_gaps.json',flashgaps)
dump('C3c_flash_schedule_only.json',flashplans)
dump('C3c_cancellation_findings.json',cancellations)
writewin('C3c_published_plan_windows.csv',union);writewin('C3c_plan_plus_external_windows.csv',unionplus)
writewin('C3c_flash_retrospective_windows.csv',retro)
summary=dict(total_high=2490,prior_eligible=978,new_linked=len(new),new_eligible=len(new_eligible),new_agreement=dict(Counter(e['agreement'] for e in new)),new_by_family=dict(Counter(e['family'] for e in new_eligible)),total_eligible=len(eligible),remaining=len(remain),remaining_by_family=dict(Counter(r['event'] for r in remain)),remaining_by_status=dict(Counter(r['status'] for r in remain)),union_intervals=len(union),union_minutes=minutes(union),union_plus_external_intervals=len(unionplus),union_plus_external_minutes=minutes(unionplus),external_missing_gdp=2,external_date_conflict_publications=1,flash_confirmed_publications_absent=len(flashgaps),flash_retrospective_minutes=minutes(retro),pmi_bulletin_count=len(bulletins),pmi_original_full_ledger_counts=dict(Counter(r['event_name'] for r in pmirows)),dol_headers=len(claims),dol_clock_agreements=sum(e['clock_agreement'] for e in claims),dol_shutdown_dates_absent=len(shutdown),eia_date_change=1,strict_certified_minutes=0,strict_permitted=0,revision_history_complete=False,unknown_minutes=2008800,excluded_minutes=7200,original_ledger_sha256=hashlib.sha256(ledger.read_bytes()).hexdigest(),original_rows=len(original))
dump('C3c_summary.json',summary)
print(json.dumps(summary,indent=2))
