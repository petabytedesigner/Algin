import glob,zipfile,subprocess,hashlib,concurrent.futures,json,csv,os
from pathlib import Path
out=Path('b_work/scans');out.mkdir(exist_ok=True)
def scan(fn):
 month=Path(fn).stem[-7:]
 with zipfile.ZipFile(fn) as z:
  report=json.loads(z.read('report.json'))
  days={int(r['start_msc']):int(r['rows']) for r in csv.DictReader(z.read('algin_tick_days.csv').decode().splitlines())}
  marker=int(z.read('algin_tick_month.complete'))
  h=hashlib.sha256()
  with (out/(month+'.txt')).open('w') as dest:
   p=subprocess.Popen(['/tmp/b_scan'],stdin=subprocess.PIPE,stdout=dest)
   with z.open('algin_tick_month.csv') as f:
    for chunk in iter(lambda:f.read(2**20),b''):h.update(chunk);p.stdin.write(chunk)
   p.stdin.close();assert p.wait()==0
  lines=(out/(month+'.txt')).read_text().splitlines()
  s=list(map(int,lines[-1].split(',')[1:]))
  actual={int(l.split(',')[1]):int(l.split(',')[2]) for l in lines if l.startswith('D,')}
  assert h.hexdigest()==report['sha256'] and s[0]==marker==report['rows'] and s[1]==report['timestamp_ties'] and all(actual.get(k,0)==v for k,v in days.items()) and set(actual)<=set(days)
  result=dict(month=month,rows=s[0],ties=s[1],different_quote_adjacent_ties=s[2],zero_spread=s[3],first_raw=s[4],last_raw=s[5],max_internal_gap_ms=s[6],internal_gaps_ge15m=s[7],empty_days=[k for k,v in days.items() if not v],raw_sha256=h.hexdigest())
  (out/(month+'.json')).write_text(json.dumps(result));print(month,s[:4],flush=True)
with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool: list(pool.map(scan,sorted(glob.glob('a4_sources/mt5-raw-ticks-*.zip'))))
