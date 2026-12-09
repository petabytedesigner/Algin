"""Hash canonical full normalized streams without storing enormous duplicate datasets."""
import subprocess,zipfile,hashlib,glob,concurrent.futures,json,csv,pathlib
root=pathlib.Path('b_work/ALGIN_v2/burime/B')
def normalize(fn):
 m=pathlib.Path(fn).stem[-7:]
 with zipfile.ZipFile(fn) as z:
  # shell pipeline only uses known binary paths; checked via pipefail
  p=subprocess.Popen(['bash','-o','pipefail','-c','/tmp/b_ordinal | sha256sum'],stdin=subprocess.PIPE,stdout=subprocess.PIPE)
  with z.open('algin_tick_month.csv') as f:
   for chunk in iter(lambda:f.read(2**20),b''):p.stdin.write(chunk)
  p.stdin.close()
  digest=p.stdout.read().decode().split()[0]
  assert p.wait()==0 and len(digest)==64
  report=json.loads(z.read('report.json'))
  print(m,digest,flush=True)
  return dict(month=m,source_rows=report['rows'],source_sha256=report['sha256'],normalized_sha256=digest,format='time_msc_raw,ordinal,bid,ask,flags; LF; header; no UTC conversion')
with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:rows=list(pool.map(normalize,sorted(glob.glob('a4_sources/mt5-raw-ticks-*.zip'))))
with (root/'B3_normalized_digest.csv').open('w') as f:
 w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
