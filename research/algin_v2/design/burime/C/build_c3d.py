"""C3d retrospective cross-check, fail closed. No changes to ledger or prior as-of overlay."""
import csv,json,hashlib,sys
from pathlib import Path
from collections import Counter,defaultdict
from datetime import date,datetime,time,timezone
from zoneinfo import ZoneInfo
from calendar_contract import iso,window,merge
P=Path(__file__).resolve().parent
def read(n):return json.loads((P/n).read_text())
def readl(n):return [json.loads(l) for l in (P/n).read_text().splitlines()]
def dump(n,x): (P/n).write_text(json.dumps(x,indent=2,sort_keys=True,ensure_ascii=False)+'\n')
def dumpl(n,x): (P/n).write_text(''.join(json.dumps(e,sort_keys=True,ensure_ascii=False)+'\n' for e in x))
def day(r):return r['server_time'][:10].replace('.','-')
def embargo(d,t,z):return iso(datetime.combine(date.fromisoformat(d),time.fromisoformat(t),ZoneInfo(z)).astimezone(timezone.utc))
def base(r):return dict(value_id=r['value_id'],event_id=r['event_id'],event=r['event'],ledger_date=day(r),reference_clocks_utc=r['reference_clocks_utc'],known_at_utc=None,actual_utc_certified=None,strict_permitted=False,revision_history_complete=False)
path=Path(sys.argv[1]); sha=hashlib.sha256(path.read_bytes()).hexdigest()
assert sha=='839beedfcdeb39a1b086de38352dc0101b054694710241229e3e30f19402b7f8'
orig=[json.loads(l) for l in path.read_text().splitlines()]
assert len(orig)==26518
rows=readl('C2_calendar_v1.jsonl')
assert len(rows)==2490
previous=read('C3c_summary.json')
prior=readl('C3c_combined_overlay.jsonl')
verified={r['value_id'] for r in prior if r['verified']}
assert len(verified)==1058
remaining=list(csv.DictReader((P/'C3c_remaining.csv').open()))
assert len(remaining)==1432
status={r['value_id']:r['status'] for r in remaining}
archive=defaultdict(list)
for e in read('C3d_eia_archive_dates.json'):archive[e['date']].append(e)
assert len(archive)==199 and sum(map(len,archive.values()))==200
eia=[r for r in rows if r['event']=='EIA Crude Oil Stocks Change']
assert len(eia)==200
eia_dates={day(r) for r in eia}
assert len(eia_dates)==200
eia_check=[]
for r in eia:
    d=day(r); match=archive.get(d,[])
    s='RETROSPECTIVE_ARCHIVE_DATE_ONLY' if match else 'EIA_ARCHIVE_DATE_CONFLICT'
    if r['value_id'] in ('186909','187093'):
        s=status[r['value_id']]
    status[r['value_id']]=s
    eia_check.append(dict(**base(r),archive_date_match=bool(match),archive_report_entries=match,source_url='https://www.eia.gov/petroleum/supply/weekly/archive/',status=s))
assert eia_dates-set(archive)=={'2023-11-08','2025-12-24','2025-12-30'}
assert set(archive)-eia_dates=={'2025-12-29','2025-12-31'}
gaps=[]
for d,sref,week in [('2025-12-29','turn399745917view0','2025-12-19'),('2025-12-31','turn399745917view1','2025-12-26')]:
    assert not any(r['source_currency']=='USD' and r['event_name']=='EIA Crude Oil Stocks Change' and day(r)==d for r in orig)
    u=d.replace('-','_')
    gaps.append(dict(external_research_id='EIA-'+d,date=d,week_ending=week,archive_entries=archive[d],source_url=f'https://www.eia.gov/petroleum/supply/weekly/archive/2025/{u}/wpsr_{u}.php',source_ref=sref,source_line=69,value_id=None,event_id=None,known_at_utc=None,actual_utc_certified=None,strict_permitted=False,ledger_status='ARCHIVE_DATE_ABSENT_FROM_LEDGER_NO_IDENTITY_REMAP'))
dump('C3d_eia_external_gaps.json',gaps)
dumpl('C3d_eia_date_checks.jsonl',eia_check)
# Diary entries are keyword-indexed date candidates, not identity or minute confirmation.
diaries=read('C3d_ecb_diary_index.json')
assert len(diaries)==41
di=defaultdict(list)
for source in diaries:
    for c in source['candidates']:
        di[c['date']].append(dict(**c,url=source['url'],ref=source['ref'],diary_publication_date=source['pub']))
lag=[r for r in rows if r['event']=='ECB President Lagarde Speech']
assert len(lag)==264
lag_check=[]
for r in lag:
    d=day(r); candidates=di.get(d,[])
    if candidates:status[r['value_id']]='DIARY_DATE_CANDIDATE_NOT_IDENTITY'
    lag_check.append(dict(**base(r),candidate_entries=candidates,status='DIARY_DATE_CANDIDATE_NOT_IDENTITY' if candidates else 'NO_RETRIEVED_DIARY_CANDIDATE',diary_candidate_count=len(candidates)))
dumpl('C3d_ecb_diary_date_checks.jsonl',lag_check)
programmes=[]
for e in read('C3d_ecb_programmes.json'):
    t=embargo(e['date'],e['local_time'],e['zone'])
    matches=[r for r in lag if day(r)==e['date'] and t in r['reference_clocks_utc']]
    # The time may be a block start, not the individual speech; no advance-proof promotion.
    programmes.append(dict(**e,programme_utc=t,matching_value_ids=[r['value_id'] for r in matches],same_date_value_ids=[r['value_id'] for r in lag if day(r)==e['date']],evidence_type='RETROSPECTIVE_PROGRAMME_SLOT_WITHOUT_VERSION_HISTORY'))
dump('C3d_ecb_programme_checks.json',programmes)
# Four final PMI publisher PDFs: contemporaneous embargo, not independently preserved advance schedule.
pmis=[]; mapping={'M':'S&P Global Manufacturing PMI','S':'S&P Global Services PMI'}
for e in read('C3d_pmi_final_reports.json'):
    matches=[r for r in rows if r['event']==mapping[e['family']] and day(r)==e['date']]
    assert len(matches)==1
    r=matches[0]
    assert e['embargo_utc']==embargo(e['date'],'09:45','America/New_York')
    assert e['embargo_utc'] in r['reference_clocks_utc']
    status[r['value_id']]='RETROSPECTIVE_EMBARGO_ONLY'
    pmis.append(dict(**base(r),source_url=e['url'],source_ref=e['ref'],header_line=e['header_line'],identity_line=e['identity_line'],embargo_utc=e['embargo_utc'],status='RETROSPECTIVE_EMBARGO_ONLY'))
dumpl('C3d_pmi_final_checks.jsonl',pmis)
# Five more month-level publisher commentaries; exact embargo evidence only for two mirrored documents.
oldflash=read('C3c_flash_external_gaps.json')
old_dates={e['date'] for e in oldflash}
flash=[]
for e in read('C3d_flash_additional_sources.json'):
    d=e['date'];assert d not in old_dates
    assert not any(r['source_currency']=='USD' and 'S&P Global' in r['event_name'] and 'PMI' in r['event_name'] and day(r)==d for r in orig)
    clock=e['embargo_utc']
    if clock:assert clock==embargo(d,'09:45','America/New_York') and e['clock_evidence']
    a,b=window(clock) if clock else (None,None)
    flash.append(dict(**e,external_research_id='SP-FLASH-US-'+d,value_id=None,event_id=None,ledger_matches=0,known_at_utc=None,actual_utc_certified=None,strict_permitted=False,
        evidence_type='PUBLISHER_COMMENTARY_PLUS_MIRRORED_EMBARGO_PDF' if clock else 'PUBLISHER_COMMENTARY_DATE_ONLY',window_start=iso(a) if a else None,window_end_exclusive=iso(b) if b else None))
assert len(flash)==5
dump('C3d_flash_external_additional.json',flash)
timed=oldflash+[e for e in flash if e['embargo_utc']]
intervals=merge([(e['window_start'],e['window_end_exclusive']) for e in timed])
minutes=sum(int((b-a).total_seconds()/60) for a,b in intervals)
with (P/'C3d_flash_retrospective_windows.csv').open('w',newline='') as f:
    w=csv.writer(f);w.writerow(['start_inclusive_utc','end_exclusive_utc','minutes','status'])
    w.writerows([iso(a),iso(b),int((b-a).total_seconds()/60),'RETROSPECTIVE_ONLY_NOT_CLEARANCE'] for a,b in intervals)
for r in remaining:r['status']=status[r['value_id']]
with (P/'C3d_remaining.csv').open('w',newline='') as f:
    w=csv.DictWriter(f,fieldnames=list(remaining[0]));w.writeheader();w.writerows(remaining)
assert not ({r['value_id'] for r in remaining}&verified)
summary=dict(total_high=2490,prior_eligible=1058,new_eligible=0,total_eligible=1058,remaining=1432,
    remaining_by_status=dict(Counter(status.values())),eia_checked=200,eia_date_matches=sum(e['archive_date_match'] for e in eia_check),eia_ledger_only_dates=sorted(eia_dates-set(archive)),eia_archive_only_dates=sorted(set(archive)-eia_dates),eia_archive_week_entries=200,eia_archive_unique_dates=199,eia_double_report_date='2023-11-15',
    ecb_diaries_reviewed=41,ecb_diaries_with_incomplete_text=sum(len(d['text_pages'])!=d['pages'] for d in diaries),ecb_diary_candidate_entries=sum(len(d['candidates']) for d in diaries),ecb_ledger_rows_checked=264,ecb_diary_date_candidate_rows=sum(bool(r['candidate_entries']) for r in lag_check),ecb_programme_slots=len(programmes),ecb_programme_clock_candidate_rows=len({r for e in programmes for r in e['matching_value_ids']}),
    pmi_final_embargo_agreements=len(pmis),flash_prior_official_pdf=29,flash_new_commentary_dates=5,flash_new_mirrored_embargo=2,flash_new_date_only=3,flash_dates_with_evidence=34,flash_nominal_timed_intervals=len(intervals),flash_nominal_timed_minutes=minutes,external_eia_dates=2,
    union_intervals=previous['union_intervals'],union_minutes=previous['union_minutes'],union_plus_external_intervals=previous['union_plus_external_intervals'],union_plus_external_minutes=previous['union_plus_external_minutes'],unknown_minutes=previous['unknown_minutes'],excluded_minutes=previous['excluded_minutes'],strict_certified_minutes=0,strict_permitted=0,revision_history_complete=False,original_ledger_sha256=sha)
dump('C3d_summary.json',summary)
print(json.dumps(summary,indent=2))
