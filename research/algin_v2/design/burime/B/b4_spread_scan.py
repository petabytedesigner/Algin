import csv,hashlib,zipfile,json,subprocess,concurrent.futures,glob,sys
from pathlib import Path
out=Path('b4_work/scans');out.mkdir(exist_ok=True)
def scan(fn):
 m=Path(fn).stem[-7:]
 if len(m)!=7 or m[4]!='-':raise ValueError(m)
 with zipfile.ZipFile(fn) as z:
  r=json.loads(z.read('report.json'))
  days={int(x['start_msc']):int(x['rows']) for x in csv.DictReader(z.read('algin_tick_days.csv').decode().splitlines())}
  h=hashlib.sha256()
  with (out/(m+'.txt')).open('w') as dest:
   p=subprocess.Popen(['/tmp/b4_scan'],stdin=subprocess.PIPE,stdout=dest)
   with z.open('algin_tick_month.csv') as f:
    for chunk in iter(lambda:f.read(2**20),b''):h.update(chunk);p.stdin.write(chunk)
   p.stdin.close();assert p.wait()==0
  l=(out/(m+'.txt')).read_text().splitlines()
  s=list(map(int,l[-1].split(',')[1:]))
  actual={int(x.split(',')[1]):int(x.split(',')[2]) for x in l if x.startswith('D,')}
  b=[x.split(',') for x in l if x.startswith('B,')]; flags=[x.split(',') for x in l if x.startswith('F,')]
  assert h.hexdigest()==r['sha256'] and s[0]==int(z.read('algin_tick_month.complete'))==r['rows'] and s[9]==r['timestamp_ties']
  assert all(actual.get(k,0)==v for k,v in days.items()) and set(actual)<=set(days)
  assert sum(int(x[2]) for x in b)==sum(int(x[2]) for x in flags)==s[0] and sum(int(x[4]) for x in b)==sum(int(x[3]) for x in flags)==s[1]
  result=dict(zip(['rows','zero_spread','zero_runs','max_zero_run_ticks','max_zero_run_span_ms','first_zero_raw','last_zero_raw','first_raw','last_raw','ties','different_quote_ties','maxgap_ms'],s))
  result.update(month=m,raw_sha256=h.hexdigest(),m15_present=len(b),m15_zero_only=sum(int(x[3])==0 for x in b),m15_with_positive=sum(int(x[3])>0 for x in b))
  (out/(m+'.json')).write_text(json.dumps(result));print(m,s[:5],flush=True)
with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:list(pool.map(scan,sys.argv[1:] or sorted(glob.glob('a4_sources/mt5-raw-ticks-*.zip'))))
