import zipfile,io,hashlib,csv,subprocess,pathlib,concurrent.futures
root=pathlib.Path('ce_work'); data=pathlib.Path('cedata'); base=pathlib.Path('d_work/ALGIN/ALGIN_v2/burime')
inv={r['source_file']:r['sha256'] for r in csv.DictReader(open(base/'A4/A4_inventari.csv',encoding='utf-8-sig')) if r['sha256']}
inv['mt5-raw-ticks-2023-02.zip']='c33ed594ffd51bf308a1441718bf2b65c6f5ddf5adbf2e6659030a6b1c97a8ff'
raw={r['month']:r for r in csv.DictReader(open(base/'B/B4_months_refined.csv'))}
def run(task):
 path,name=task
 blob=path.read_bytes() if name==path.name else zipfile.ZipFile(path).read(name)
 assert hashlib.sha256(blob).hexdigest()==inv[name],name
 month=name[-11:-4]; z=zipfile.ZipFile(io.BytesIO(blob)); digest=hashlib.sha256()
 out=root/(month+'.csv')
 with z.open('algin_tick_month.csv') as f,out.open('wb') as dest:
  p=subprocess.Popen([str(root/'aggregate')],stdin=subprocess.PIPE,stdout=dest)
  while chunk:=f.read(1048576): digest.update(chunk);p.stdin.write(chunk)
  p.stdin.close(); assert p.wait()==0,name
 assert digest.hexdigest()==raw[month]['raw_sha256'],name
 rows=list(csv.reader(out.open()));assert sum(int(r[5]) for r in rows)==int(raw[month]['rows']);assert sum(int(r[6]) for r in rows)==int(raw[month]['zero_spread'])
 print(month,len(rows),flush=True)
tasks=[]
for path in sorted(data.glob('*.zip')):
 if 'MT5_' in path.name: tasks.extend((path,n) for n in zipfile.ZipFile(path).namelist() if n.endswith('.zip'))
 elif path.name.startswith('mt5-'): tasks.append((path,path.name))
assert len(tasks)==46,len(tasks)
with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:list(ex.map(run,tasks))
