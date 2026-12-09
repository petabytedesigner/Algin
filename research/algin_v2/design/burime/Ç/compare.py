import csv,collections as C,datetime as dt,hashlib,zipfile,io,json,statistics, pathlib
from decimal import Decimal
from fractions import Fraction
P=pathlib.Path('ce_work'); B=pathlib.Path('d_work/ALGIN/ALGIN_v2/burime/B');Q=900000
def ms(s):return int(dt.datetime.fromisoformat(s.replace('Z','+00:00')).timestamp()*1000)
def iso(ts):return dt.datetime.fromtimestamp(ts/1000,dt.timezone.utc).isoformat().replace('+00:00','Z')
z=zipfile.ZipFile('cedata/ALGIN_A4_Arkivat_Historike.zip'); b=zipfile.ZipFile(io.BytesIO(z.read('ALGIN_Historiku_Backup_2026-12-02.zip'))); a=zipfile.ZipFile(io.BytesIO(b.read('artifacts/github-actions-artifact-15022537585.zip')))
d=a.read(a.namelist()[0]);manifest=json.loads(a.read(a.namelist()[1]));assert hashlib.sha256(d).hexdigest()==manifest['payload_sha256']=='b48e0f98a2fe948d83afd1d384ae8b23e28b04c1275425c06b543cf75dce5466'
payload=json.loads(d);assert payload['instrument']=='EUR_USD' and payload['granularity']=='M15'
ref={}
for c in payload['candles']:
 k=ms(c['time']);assert c['complete'] is True and k%Q==0 and (not ref or k>next(reversed(ref)))
 v=[int(Decimal(c['mid'][x])*200000000) for x in 'ohlc'];assert 0<v[2]<=min(v[0],v[3])<=max(v[0],v[3])<=v[1];ref[k]=v
bars={}
for p in sorted(P.glob('20??-??.csv')):
 for r in csv.reader(p.open()):
  k,o,h,l,c,n,z,f,t,g=map(int,r);assert k not in bars and k<=f<=t<k+Q and 0<l<=min(o,c)<=max(o,c)<=h and 0<=z<=n
  bars[k]=(o,h,l,c,n,z,f,t,g)
from zoneinfo import ZoneInfo
H=ZoneInfo('Europe/Helsinki')
existing={ms(r['raw_m15_start']+'Z'):r for r in csv.DictReader((B/'B4_cells_refined.csv').open())}
def candidate(k):
 n=dt.datetime.fromtimestamp(k/1000,dt.timezone.utc).replace(tzinfo=None); u=set()
 for fold in (0,1):
  a=n.replace(tzinfo=H,fold=fold).astimezone(dt.timezone.utc)
  if a.astimezone(H).replace(tzinfo=None)==n:u.add(int(a.timestamp()*1000))
 return ';'.join(iso(x) for x in sorted(u))
cells=[]
for k in range(ms('2023-01-01T00:00:00Z'),ms('2026-11-01T00:00:00Z'),Q):
 if k in existing:r=existing[k]
 else:
  v=bars[k];raw=iso(k)[:-1];assert v[4]>v[5]
  r=dict(month=raw[:7],raw_m15_start=raw,utc_candidates=candidate(k),classification='POSITIVE_PRESENT',rows=str(v[4]),zero=str(v[5]))
 cells.append(r)
assert len(cells)==134400
cls=C.Counter(); matched={}; stats=C.defaultdict(C.Counter); values=[[] for _ in range(4)]; used=set(); amb=0; unc=0
# compare matching by candidate UTC only; preserve raw coordinate and source data separately.
with (P/'comparison.csv').open('w') as fo:
 w=csv.writer(fo);w.writerow(['raw_start','utc_candidate','classification','mt5_o','mt5_h','mt5_l','mt5_c','oanda_o','oanda_h','oanda_l','oanda_c','delta_o_pips','delta_h_pips','delta_l_pips','delta_c_pips'])
 for r in cells:
  k=ms(r['raw_m15_start']+'Z');cat=r['classification'];cls[cat]+=1;v=bars.get(k);us=r['utc_candidates'].split(';') if r['utc_candidates'] else []
  assert (v is not None)==(cat in ('POSITIVE_PRESENT','ZERO_ONLY'))
  if v:
   assert v[4]==int(r['rows']) and v[5]==int(r['zero'])
   if len(us)!=1:amb+=1;continue
   u=ms(us[0]); assert u not in used;used.add(u)
   if u not in ref:unc+=1;continue
   other=ref[u]; dif=[(v[i]-other[i])/20000 for i in range(4)];matched[u]=cat; t=stats[r['month']];t['matched']+=1
   for i,x in enumerate(dif):values[i].append(x);t['abs_'+str(i)]+=abs(x)
   w.writerow([r['raw_m15_start'],us[0],cat,*[str(Decimal(x)/200000000) for x in v[:4]],*[str(Decimal(x)/200000000) for x in other],*dif])
print('CLASSES',cls,'bars',len(bars),'ticks',sum(x[4] for x in bars.values()),'matches',len(matched),'mt5-only',unc,'ambiguous',amb,'oanda-only',len(set(ref)-set(matched)),C.Counter(matched.values()))
for k,v in zip('OHLC',values):
 av=sorted(map(abs,v));print(k,'mean signed',statistics.mean(v),'mae',statistics.mean(av),'median',statistics.median(av),'p95',av[int(.95*(len(av)-1))],'max',max(av),'exact',sum(x==0 for x in v))
print('OANDA only',[(iso(k),ref[k]) for k in sorted(set(ref)-set(matched))[:5]])
print('monthly closes MAE min/max',min((s['abs_3']/s['matched'],m) for m,s in stats.items()),max((s['abs_3']/s['matched'],m) for m,s in stats.items()))
# Warmup model: raw ordered cells; zero only remains observed for price; no artificial bars.
# Compare strict wall-clock and reference-closure-skipping (hypothesis only).
# Also conservative spread sensitivity excluding ZERO_ONLY, without imputing.
policies=['contiguous','reference_skip','positive_only','reference_no_single']; runs={p:0 for p in policies}; results={p:{n:[] for n in (15,50,200)} for p in policies}; counts=C.Counter(); monthly=C.defaultdict(C.Counter)
max_bar=max(bars)
for r in cells:
 k=ms(r['raw_m15_start']+'Z');cat=r['classification'];mo=r['month'];us=r['utc_candidates'].split(';') if r['utc_candidates'] else []
 observed=cat in ('POSITIVE_PRESENT','ZERO_ONLY') and len(us)==1 and k!=max_bar
 if observed:counts['observed_unique']+=1
 for p in policies:
  qualifies=observed and (p!='positive_only' or cat=='POSITIVE_PRESENT') and (p!='reference_no_single' or bars[k][4]>1)
  if qualifies:
   runs[p]+=1
   for n in (15,50,200):
    if runs[p]>=n:results[p][n].append((k,us[0]));monthly[mo][p+str(n)]+=1
  elif p!='contiguous' and cat in ('WEEKEND_REFERENCE_CANDIDATE','HOLIDAY_REFERENCE_CANDIDATE','DST_NONEXISTENT_CANDIDATE'):
   pass
  else:runs[p]=0
print('observed',counts)
for p,rs in results.items():
 for n,v in rs.items():print(p,n,len(v),'first',v[0][1],'last',v[-1][1],'firstraw',iso(v[0][0]),'lastraw',iso(v[-1][0]),'excluded',counts['observed_unique']-len(v))
print('monthly sample',[(m,dict(monthly[m])) for m in ['2023-01','2023-02','2026-10']])
print('EMA50 seed residual', (49/51)**49,(49/51)**199)
print('intrabar max gap >=60s',sum(x[8]>=60000 for x in bars.values()),'single tick',sum(x[4]==1 for x in bars.values()))

with (P/'warmup_monthly.csv').open('w') as fo:
 w=csv.writer(fo);keys=[p+str(n) for p in policies for n in (15,50,200)];w.writerow(['month',*keys]);w.writerows([m,*[s[k] for k in keys]] for m,s in sorted(monthly.items()))
with (P/'warmup_intervals.csv').open('w') as fo:
 w=csv.writer(fo);w.writerow(['policy','window','candidate_start_raw','candidate_end_raw_exclusive','bars'])
 for p,rs in results.items():
  for n,v in rs.items():
   start=prev=v[0][0];count=1
   for k,_ in v[1:]:
    if k!=prev+Q:w.writerow([p,n,iso(start)[:-1],iso(prev+Q)[:-1],count]);start=k;count=0
    count+=1;prev=k
   w.writerow([p,n,iso(start)[:-1],iso(prev+Q)[:-1],count])
