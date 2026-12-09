"""Audit-only calendar projection, no certification of MT5 timezone/tradeability."""
from pathlib import Path
import csv, json, zipfile, io, hashlib, datetime as dt, collections as C, statistics
from zoneinfo import ZoneInfo
P=Path('b4_work/ALGIN_v2/burime/B'); S=Path('b4_work/scans')
UTC=dt.timezone.utc; H=ZoneInfo('Europe/Helsinki'); Q=900000
def iso(t):return dt.datetime.fromtimestamp(t/1000,UTC).isoformat().replace('+00:00','Z')
def raw(t):return iso(t).replace('Z','')
def ms(s):return int(dt.datetime.fromisoformat(s.replace('Z','+00:00')).timestamp()*1000)
def write(name, rows):
 with (P/name).open('w',newline='',encoding='utf8') as f:
  w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
with zipfile.ZipFile('a4_sources/ALGIN_Historiku_Backup_2026-12-02.zip') as z:
 with zipfile.ZipFile(io.BytesIO(z.read('artifacts/github-actions-artifact-15022537585.zip'))) as q:
  payload=q.read(q.namelist()[0]); manifest=json.loads(q.read(q.namelist()[1]))
assert hashlib.sha256(payload).hexdigest()==manifest['payload_sha256']
candles=json.loads(payload)['candles']; ref={ms(c['time']):float(c['mid']['c']) for c in candles if c['complete']}
# Build explicit reference gap map to avoid inferring unsupported holidays.
closed={}
for g in manifest['gaps']:
 reason=g.get('reason',g['classification'])
 if reason in ('WEEKEND_CLOSED','DOCUMENTED_HOLIDAY_ENVELOPE'):
  for u in range(ms(g['from']),ms(g['to']),Q):
   closed[u]='WEEKEND_REFERENCE_CANDIDATE' if reason=='WEEKEND_CLOSED' else 'HOLIDAY_REFERENCE_CANDIDATE'
def candidates(k):
 n=dt.datetime.fromtimestamp(k/1000, UTC).replace(tzinfo=None)
 # Round-trip validation includes both possibilities on fall-back and rejects nonexistent spring-forward cells.
 u=set()
 for fold in (0,1):
  local=n.replace(tzinfo=H,fold=fold)
  a=local.astimezone(UTC)
  if a.astimezone(H).replace(tzinfo=None)==n: u.add(int(a.timestamp()*1000))
 return sorted(u)
def kind(k):
 us=candidates(k)
 if not us:return 'DST_NONEXISTENT_CANDIDATE',us
 ks=[('REFERENCE_OPEN' if u in ref else closed.get(u,'REFERENCE_UNCOVERED')) for u in us]
 return (ks[0] if len(set(ks))==1 else 'DST_AMBIGUOUS_REFERENCE'),us
data={}; flags=[]; bars={}
for f in sorted(S.glob('*.json')):
 m=f.stem; data[m]=json.loads(f.read_text())
 for l in f.with_suffix('.txt').read_text().splitlines():
  x=l.split(',')
  if x[0]=='B':bars[int(x[1])]=(int(x[2]),int(x[3]),int(x[4]),float(x[5]))
  if x[0]=='F':
   vals=list(map(int,x[1:]))
   flags.append(dict(month=m,**dict(zip(['flags','rows','zero','zero_enter','zero_exit','bid_changed','ask_changed','bid_flag_missing','ask_flag_missing'],vals)),bid_bit=bool(vals[0]&2),ask_bit=bool(vals[0]&4),other_bits=vals[0]&~6))
write('B4_flags.csv',flags)
# Validate calendar hypothesis against each qualified day from B2; never extrapolate certified UTC.
dailies=list(csv.DictReader((P/'B2_daily_clock.csv').open()))
clock_check=[]
for r in dailies:
 if r['candidate_qualified']!='True':continue
 noon=dt.datetime.fromisoformat(r['raw_date']+'T12:00:00').replace(tzinfo=H)
 actual=int(noon.utcoffset().total_seconds()//60); expected=int(r['raw_minus_utc_minutes'])
 clock_check.append(dict(raw_date=r['raw_date'],empirical_minutes=expected,calendar_minutes=actual,match=actual==expected))
assert all(r['match'] for r in clock_check)
write('B4_clock_calendar_check.csv',clock_check)
# Also compute Feb daily empirical candidates if recovered using original method.
feb=[]
for d in range(ms('2023-02-01T00:00:00Z'),ms('2023-03-01T00:00:00Z'),86400000):
 vs=[(k,v[3]) for k,v in bars.items() if d<=k<d+86400000 and all(k-o*60000 in ref for o in range(-240,241,15))]
 if len(vs)<24:continue
 rank=sorted((sum(abs(v-ref[k-o*60000])*10000 for k,v in vs)/len(vs),o) for o in range(-240,241,15))
 e,o=rank[0];e2,o2=rank[1]
 feb.append(dict(raw_date=raw(d)[:10],common_bars=len(vs),offset_minutes=o,mae_pips=round(e,4),margin_pips=round(e2-e,4),qualified=e<=2 and e2-e>=0.35))
if feb:write('B4_feb_clock.csv',feb)
rows=[]; gaps=[]; cells=[]
categories=['WEEKEND_REFERENCE_CANDIDATE','HOLIDAY_REFERENCE_CANDIDATE','DST_NONEXISTENT_CANDIDATE','DST_AMBIGUOUS_REFERENCE','REFERENCE_OPEN','REFERENCE_UNCOVERED']
for y in range(2023,2027):
 for m in range(1,13):
  if (y,m)>(2026,10):break
  mo=f'{y}-{m:02}'; s=data.get(mo)
  lo=ms(f'{mo}-01T00:00:00Z'); hi=ms(f'{y+(m==12)}-{m%12+1:02}-01T00:00:00Z')
  cnt=C.Counter(); run=None
  for k in range(lo,hi,Q):
   if s is None:cat='MISSING_EXPORT';us=candidates(k)
   elif k in bars:
    cat='ZERO_ONLY' if bars[k][1]==0 else 'POSITIVE_PRESENT'; us=candidates(k)
   else:cat,us=kind(k)
   cnt[cat]+=1
   if cat not in ('POSITIVE_PRESENT',):
    cells.append(dict(month=mo,raw_m15_start=raw(k),utc_candidates=';'.join(iso(u) for u in us),classification=cat,rows=bars.get(k,(0,0,0,0))[0],positive=bars.get(k,(0,0,0,0))[1],zero=bars.get(k,(0,0,0,0))[2]))
   if run is not None and run[0]!=cat:
    if run[0]!='POSITIVE_PRESENT':gaps.append(dict(month=mo,raw_from=raw(run[1]),raw_to_exclusive=raw(k),classification=run[0],m15_cells=(k-run[1])//Q))
    run=None
   if run is None:run=(cat,k)
  if run and run[0]!='POSITIVE_PRESENT':gaps.append(dict(month=mo,raw_from=raw(run[1]),raw_to_exclusive=raw(hi),classification=run[0],m15_cells=(hi-run[1])//Q))
  base=dict(month=mo,status='RAW_PRESENT_RESEARCH_ONLY' if s else 'MISSING_EXPORT',rows=s['rows'] if s else 0,zero_spread=s['zero_spread'] if s else 0,zero_pct=round(s['zero_spread']/s['rows']*100,4) if s else '',zero_runs=s['zero_runs'] if s else '',max_zero_run_ticks=s['max_zero_run_ticks'] if s else '',max_zero_run_span_ms=s['max_zero_run_span_ms'] if s else '',raw_first=raw(s['first_raw']) if s else '',raw_last=raw(s['last_raw']) if s else '',raw_sha256=s['raw_sha256'] if s else '',raw_grid_cells=(hi-lo)//Q,m15_positive_present=cnt['POSITIVE_PRESENT'],m15_zero_only=cnt['ZERO_ONLY'])
  base.update({c.lower():cnt[c] for c in categories})
  base.update(missing_export=cnt['MISSING_EXPORT'],utc_status='CANDIDATE_ONLY_NOT_CERTIFIED',execution_eligibility='NOT_APPROVED')
  assert sum(cnt.values())==(hi-lo)//Q
  if s:assert cnt['POSITIVE_PRESENT']==s['m15_with_positive'] and cnt['ZERO_ONLY']==s['m15_zero_only']
  rows.append(base)
write('B4_months_refined.csv',rows);write('B4_intervals_refined.csv',gaps);write('B4_cells_refined.csv',cells)
print('MONTHS',len(rows),'CLOCK',len(clock_check),'FEB',len(feb))
cols=['rows','zero_spread','raw_grid_cells','m15_positive_present','m15_zero_only']+[c.lower() for c in categories]+['missing_export']
print({c:sum(r[c] for r in rows) for c in cols})
print('REFERENCE_OPEN interval details')
for g in gaps:
 if g['classification']=='REFERENCE_OPEN':print(g)
print('UNCOVERED intervals')
for g in gaps:
 if g['classification']=='REFERENCE_UNCOVERED':print(g)
