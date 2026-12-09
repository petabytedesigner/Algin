"""Validate same-source probe and compare to immutable original raw evidence; never merge."""
from pathlib import Path
from collections import defaultdict,Counter
import csv,io,zipfile,hashlib,json,sys
from decimal import Decimal
P=Path('b4_work/ALGIN_v2/burime/B')
req=list(csv.DictReader((P/'B4_probe_requests.csv').open()))
requests={x['id']:x for x in req}; assert len(requests)==len(req)
def digest(rows):
 h=hashlib.sha256()
 for r in rows:h.update((','.join(r)+'\n').encode('ascii'))
 return h.hexdigest()
with zipfile.ZipFile(sys.argv[1]) as z:
 assert z.testzip() is None
 assert z.read('algin_tick_month.complete').decode('ascii').strip()=='PROBE_COMPLETE'
 summary=list(csv.DictReader(z.read('algin_tick_month.csv').decode('ascii').splitlines()))
 tick=defaultdict(list)
 for r in csv.DictReader(z.read('algin_tick_days.csv').decode('ascii').splitlines()):
  i=r['id']; assert i in requests
  row=(r['time_msc_raw'],r['bid'],r['ask'],r['flags']); t=int(row[0]); x=requests[i]
  assert int(x['lo_ms'])<=t<int(x['hi_exclusive_ms'])
  assert not tick[i] or t>=int(tick[i][-1][0])
  tick[i].append(row)
assert len(summary)==len(req) and {r['id'] for r in summary}==set(requests)
original=defaultdict(list)
# each requested window strictly within a month; E edges cover month endpoints
for month in sorted({r['raw_from'][:7] for r in req}):
 subset=[r for r in req if r['raw_from'][:7]==month]
 ends=max(int(r['hi_exclusive_ms']) for r in subset)
 with zipfile.ZipFile(f'a4_sources/mt5-raw-ticks-{month}.zip') as z, z.open('algin_tick_month.csv') as f:
  for r in csv.reader(io.TextIOWrapper(f,encoding='ascii')):
   if r[0]=='time_msc_raw':continue
   t=int(r[0])
   if t>=ends:break
   for x in subset:
    if int(x['lo_ms'])<=t<int(x['hi_exclusive_ms']):original[x['id']].append(tuple(r))
res=[]
for r in summary:
 i=r['id']; x=requests[i]; n={k:int(v) for k,v in r.items() if k!='id'}
 assert n['lo']==int(x['lo_ms']) and n['hi_exclusive']==int(x['hi_exclusive_ms'])
 a=tick[i]; b=original[i]; assert n['info_out_of_range']==0
 assert max(0,n['info_count'])==len(a)
 if n['info_count']>=0:
  assert n['info_zero']==sum(Decimal(z[1])==Decimal(z[2]) and Decimal(z[1])>0 for z in a)
  assert n['info_positive']==sum(Decimal(z[2])>Decimal(z[1])>0 for z in a)
  if a:assert n['info_first']==int(a[0][0]) and n['info_last']==int(a[-1][0])
 if x['purpose']=='SPREAD_CONTROL':
  result='EXACT_RAW_REPRODUCED' if a==b and n['info_error']==0 else 'RAW_MISMATCH_OR_QUERY_ERROR'
 elif n['info_count']>0:
  result='NEW_SOURCE_ROWS_CANDIDATE' if n['info_error']==0 else 'PARTIAL_QUERY_ROWS_NOT_APPROVED'
 elif n['info_error']!=0 or n['info_count']<0 or n['all_error']!=0 or n['all_count']<0:
  result='SOURCE_QUERY_UNVERIFIED'
 elif n['all_count']>0:result='OTHER_TICK_TYPES_PRESENT'
 elif n['m1_count']>0:result='NO_TICKS_BUT_M1_PRESENT'
 else:result='NO_TICKS_RETURNED_ON_REQUERY_NOT_CLOSURE_PROOF'
 res.append(dict(**x,**{k:v for k,v in n.items() if k not in ('lo','hi_exclusive')},original_rows=len(b),original_zero=sum(Decimal(z[1])==Decimal(z[2]) and Decimal(z[1])>0 for z in b),original_digest=digest(b),probe_digest=digest(a),result=result))
with (P/'B4_probe_result.csv').open('w',newline='') as f:
 w=csv.DictWriter(f,fieldnames=list(res[0]));w.writeheader();w.writerows(res)
print('RESULTS',Counter(r['result'] for r in res))
for r in res:print(r['id'],r['purpose'],r['result'],r['original_rows'],r['info_count'],r['info_error'],r['all_count'],r['all_error'],r['m1_count'],r['m1_error'],r['info_zero'])
