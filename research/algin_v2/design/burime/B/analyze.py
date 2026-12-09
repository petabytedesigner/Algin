import zipfile,io,json,csv,datetime as dt,statistics as st,collections as C, pathlib,hashlib
P=pathlib.Path('b_work/ALGIN_v2/burime/B'); S=pathlib.Path('b_work/scans')
UTC=dt.timezone.utc
def iso(ms): return dt.datetime.fromtimestamp(ms/1000,UTC).isoformat().replace('+00:00','Z')
def ms(s): return int(dt.datetime.fromisoformat(s.replace('Z','+00:00')).timestamp()*1000)
def day(t):return t//86400000*86400000
def write(n,rows):
 with (P/n).open('w',newline='') as f:
  w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
z=zipfile.ZipFile('a4_sources/ALGIN_Historiku_Backup_2026-12-02.zip')
i=zipfile.ZipFile(io.BytesIO(z.read('artifacts/github-actions-artifact-15022537585.zip')))
payload=i.read(i.namelist()[0]); manifest=json.loads(i.read(i.namelist()[1])); ref={ms(c['time']):float(c['mid']['c']) for c in json.loads(payload)['candles'] if c['complete']}
print('ref hash',hashlib.sha256(payload).hexdigest(),manifest['payload_sha256'])
bar={}; ties=[]; gaps=[]; stats={}
for f in sorted(S.glob('*.json')):
 m=f.stem; stats[m]=json.loads(f.read_text())
 for l in f.with_suffix('.txt').read_text().splitlines():
  v=l.split(',')
  if v[0]=='B':bar[int(v[1])]=float(v[2])
  if v[0]=='G':gaps.append((m,int(v[1]),int(v[2])))
  if v[0]=='T':ties.append(dict(month=m,raw_msc=v[1],bid1=v[2],ask1=v[3],bid2=v[4],ask2=v[5]))
write('B3_tie_examples.csv',ties)
# Compare on common interior reference pairs to avoid offset-dependent counts. Candidate offset=raw coordinate minus UTC.
daily=C.defaultdict(list)
for k,v in bar.items(): daily[day(k)].append((k,v))
offsets=list(range(-240,241,15)); results=[]; best={}
for d,vals in sorted(daily.items()):
 common=[(k,v) for k,v in vals if all(k-o*60000 in ref for o in offsets)]
 if len(common)<24: continue
 ranks=sorted((sum(abs(v-ref[k-o*60000])*10000 for k,v in common)/len(common),o) for o in offsets)
 err,o=ranks[0]; e2,o2=ranks[1]; qualified=err<=2 and e2-err>=0.35
 best[d]=o if qualified else None
 results.append(dict(raw_date=iso(d)[:10],common_bars=len(common),raw_minus_utc_minutes=o,mae_pips=round(err,4),next_offset=o2,next_mae_pips=round(e2,4),margin_pips=round(e2-err,4),candidate_qualified=qualified))
write('B2_daily_clock.csv',results)
print('daily',len(results),C.Counter((r['raw_minus_utc_minutes'],r['candidate_qualified']) for r in results))
# DST date windows US and Europe for 2023-26, both directions. List observed qualifying offsets around each.
import calendar
def sunday(y,m,n,last=False):
 ds=[d for d in range(1,calendar.monthrange(y,m)[1]+1) if dt.date(y,m,d).weekday()==6]
 return dt.date(y,m,ds[-1] if last else ds[n-1])
dst=[]
for y in range(2023,2027):
 for region,direction,d in [('US','spring',sunday(y,3,2)),('EU','spring',sunday(y,3,1,True)),('EU','autumn',sunday(y,10,1,True)),('US','autumn',sunday(y,11,1))]:
  for side,start,end in [('before',-5,-1),('after',1,5)]:
   matches=[r for r in results if start<=(dt.date.fromisoformat(r['raw_date'])-d).days<=end]
   qualified=[r for r in matches if r['candidate_qualified']]
   dst.append(dict(region=region,direction=direction,boundary=str(d),side=side,days_tested=len(matches),qualified_days=len(qualified),offsets=';'.join(f'{k}:{v}' for k,v in sorted(C.Counter(r['raw_minus_utc_minutes'] for r in qualified).items())),dates=';'.join(r['raw_date'] for r in qualified),status='CANDIDATE_ONLY' if qualified else 'NO_EVIDENCE'))
write('B2_DST_boundaries.csv',dst)
# Month summary (candidate mapping only, bars with independently qualifying daily alignment)
months=[f'{y}-{m:02}' for y in range(2023,2027) for m in range(1,13) if (y,m)<=(2026,10)]
rows=[]; gaprows=[]
for m in months:
 s=stats.get(m); count=C.Counter(r['raw_minus_utc_minutes'] for r in results if r['raw_date'].startswith(m) and r['candidate_qualified'])
 if not s:
  rows.append(dict(month=m,status='MISSING_EXPORT',rows=0,raw_first='',raw_last='',ties=0,different_quote_ties=0,zero_spread=0,empty_raw_days='',max_internal_gap_ms='',internal_gaps_ge15m='',offset_candidate_minutes='',qualified_days=0,reference_open_missing_bars='',weekend_reference_missing_bars='',holiday_reference_missing_bars='',unverified_missing_bars='',raw_sha256='',utc_status='UNVERIFIED',notes='Entire raw interval unavailable; B1 date substitution defect'))
  continue
 rs=[r for r in results if r['raw_date'].startswith(m)]; all_offsets=C.Counter(r['raw_minus_utc_minutes'] for r in rs if r['candidate_qualified'])
 rows.append(dict(month=m,status='RAW_PRESENT_RESEARCH_ONLY',rows=s['rows'],raw_first=iso(s['first_raw']).replace('Z',' [RAW]'),raw_last=iso(s['last_raw']).replace('Z',' [RAW]'),ties=s['ties'],different_quote_ties=s['different_quote_adjacent_ties'],zero_spread=s['zero_spread'],empty_raw_days=';'.join(iso(k)[:10] for k in s['empty_days']),max_internal_gap_ms=s['max_internal_gap_ms'],internal_gaps_ge15m=s['internal_gaps_ge15m'],offset_candidate_minutes=';'.join(f'{k}:{v}' for k,v in sorted(count.items())),qualified_days=sum(count.values()),reference_open_missing_bars=0,weekend_reference_missing_bars=0,holiday_reference_missing_bars=0,unverified_missing_bars=0,raw_sha256=s['raw_sha256'],utc_status='UNVERIFIED',notes='Zero spread quarantined; no interpolation; reference-only gap classes'))
 # Full raw grid incl leading/trailing gaps; use nearest qualified day offset only if neighbours agree, restrict to <=7 days.
 start=ms(m+'-01T00:00:00Z'); y,mo=map(int,m.split('-')); end=ms(f'{y+(mo==12)}-{mo%12+1:02}-01T00:00:00Z')
 def off(k):
  d=day(k)
  if best.get(d) is not None:return best[d]
  prev=next((best.get(d-j*86400000) for j in range(1,8) if best.get(d-j*86400000) is not None),None)
  nxt=next((best.get(d+j*86400000) for j in range(1,8) if best.get(d+j*86400000) is not None),None)
  return prev if prev is not None and prev==nxt else None
 cl=C.Counter(); current=None
 for k in range(start,end,900000):
  if k in bar: category=None
  else:
   o=off(k); u=k-o*60000 if o is not None else None
   label=next((g.get('reason',g['classification']) for g in manifest['gaps'] if u is not None and ms(g['from'])<=u<ms(g['to'])),None)
   if u is None:category='UNVERIFIED'
   elif u in ref: category='REFERENCE_OPEN'
   elif label=='WEEKEND_CLOSED':category='WEEKEND_REFERENCE'
   elif label=='DOCUMENTED_HOLIDAY_ENVELOPE':category='HOLIDAY_REFERENCE'
   else:category='UNVERIFIED'
   cl[category]+=1
  if current is not None and category!=current[0]:
   gaprows.append(dict(month=m,raw_from=iso(current[1]).replace('Z',''),raw_to_exclusive=iso(k).replace('Z',''),classification=current[0],missing_M15_bars=(k-current[1])//900000));current=None
  if category and current is None:current=(category,k)
 if current:gaprows.append(dict(month=m,raw_from=iso(current[1]).replace('Z',''),raw_to_exclusive=iso(end).replace('Z',''),classification=current[0],missing_M15_bars=(end-current[1])//900000))
 for c,k in [('REFERENCE_OPEN','reference_open_missing_bars'),('WEEKEND_REFERENCE','weekend_reference_missing_bars'),('HOLIDAY_REFERENCE','holiday_reference_missing_bars'),('UNVERIFIED','unverified_missing_bars')]: rows[-1][k]=cl[c]
write('B4_months.csv',rows);write('B4_gap_intervals.csv',gaprows)
print('totals', {k:sum(int(r[k] or 0) for r in rows) for k in ['rows','ties','different_quote_ties','zero_spread','reference_open_missing_bars','weekend_reference_missing_bars','holiday_reference_missing_bars','unverified_missing_bars']})
print('manifest classes',C.Counter(g['classification'] for g in manifest['gaps']))
