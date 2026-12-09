from policy import *
from data.market_sessions import MarketSessions
from pathlib import Path
from collections import Counter
import csv
m=MarketSessions();t=utc('2023-01-01T00:00:00Z');end=utc('2026-11-01T00:00:00Z');n=0
while t<end:
 assert session(t)==(m.can_trade(t),m.active_session(t));assert session(t,False)[0]==m.market_week_open(t)
 n+=1;t+=timedelta(minutes=15)
print('M15 session parity',n)
c=Counter();p=Path(__file__).resolve().parents[2]/'C'
for r in csv.DictReader((p/'C4_partition.csv').open()):
 a,b=utc(r['start_inclusive_utc']),utc(r['end_exclusive_utc']);assert int((b-a).total_seconds()/60)==int(r['minutes']);c[r['strict_status']]+=int(r['minutes'])
print('C4 strict status minutes',dict(c))
for f in ['C3c_published_plan_windows.csv','C3c_plan_plus_external_windows.csv']:
 rows=list(csv.DictReader((p/f).open()));print(f,len(rows),sum(int(r['minutes']) for r in rows))
