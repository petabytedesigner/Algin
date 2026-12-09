"""Isolated reference for DH, not operational or broker connected."""
from fractions import Fraction as F
from dataclasses import dataclass,asdict
from datetime import datetime,timezone,timedelta
import hashlib,json,sqlite3
Q=900
POLICY="algin-v2-D-R1-R4"
def digest(x):return hashlib.sha256(json.dumps(x,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()
def ts(s):
 d=datetime.fromisoformat(s.replace('Z','+00:00'))
 if d.utcoffset()!=timedelta(0) or d.second or d.microsecond or d.minute%15:raise ValueError('invalid time')
 return int(d.timestamp())
def iso(t):return datetime.fromtimestamp(t,timezone.utc).isoformat().replace('+00:00','Z')
def price(x):
 if isinstance(x,bool):raise ValueError('boolean price')
 v=F(str(x));return v
def bar(t,o,h,l,c,complete=True):return dict(time=iso(t),open=str(o),high=str(h),low=str(l),close=str(c),complete=complete)
def vals(b):
 if b.get('complete') is not True:raise ValueError('incomplete')
 t=ts(b['time']);o,h,l,c=[price(b[k]) for k in ('open','high','low','close')]
 if not 0<l<=min(o,c)<=max(o,c)<=h:raise ValueError('invalid OHLC')
 return t,o,h,l,c
def atr(bars):
 a=[vals(b) for b in bars[-15:]]
 if len(a)!=15:raise ValueError('ATR unavailable')
 return sum(max(h-l,abs(h-p[4]),abs(l-p[4])) for p,(_,o,h,l,c) in zip(a,a[1:]))/14
def swings(a):
 out=[]
 for j in range(2,len(a)-2):
  for i,side,cmp in ((2,'HIGH',lambda x,y:x>y),(3,'LOW',lambda x,y:x<y)):
   if all(cmp(a[j][i],a[q][i]) for q in (j-2,j-1,j+1,j+2)):out.append((j,side,a[j][i]))
 return out
def classification(points,direction):
 h=[x[2] for x in points if x[1]=='HIGH'];l=[x[2] for x in points if x[1]=='LOW']
 trend=None
 if len(h)>1 and len(l)>1:
  if h[-1]>h[-2] and l[-1]>l[-2]:trend='LONG'
  if h[-1]<h[-2] and l[-1]<l[-2]:trend='SHORT'
 return 'BREAK_UNCLASSIFIED' if trend is None else 'BOS' if trend==direction else 'CHoCH'
@dataclass(frozen=True)
class Snapshot:
 instrument:str; direction:str; pivot_time:str; pivot_known_at:str; breakout_time:str; breakout_closed_at:str; expires_at:str; pivot:str; atr_ref:str; atr_breakout:str; low:str; high:str; classification:str; structure_quality:str; setup_id:str; source:str; dataset_sha:str; policy:str; history_sha:str; breakout_bar_sha:str
def discover(bars,instrument,direction,source,dataset_sha):
 if direction not in ('LONG','SHORT') or len(bars)<16:return None
 a=[vals(b) for b in bars];k=len(a)-1
 # historical validated UTC or research candidate coordinate, no gaps in prototype
 if any(y[0]-x[0]!=Q for x,y in zip(a,a[1:])):return None
 points=swings(a[:-1]);ps=[x for x in points if x[1]==('HIGH' if direction=='LONG' else 'LOW')]
 if not ps:return None
 j,_,p=ps[-1];ar=atr(bars[:-1]);ak=atr(bars)
 if ar<=0:return None
 prev,c=a[-2][4],a[-1][4]
 if not (prev<=p and c>p+ar/20 if direction=='LONG' else prev>=p and c<p-ar/20):return None
 lo,hi=p-ar/5,p+ar/5
 if lo<=0:return None
 # preserve existing stable ID form, provenance separate
 pt,bt=iso(a[j][0]),iso(a[k][0]);key=json.dumps(('M15',instrument,direction,pt,bt),separators=(',',':'),ensure_ascii=True)
 sid='algin-setup-'+hashlib.sha256(key.encode('ascii')).hexdigest()[:40]
 spacing=points[-1][0]-points[-2][0] if len(points)>1 else -1
 quality=F(0) if spacing<0 else F(2,5) if spacing<5 else F(7,10) if spacing<10 else F(1)
 return Snapshot(instrument,direction,pt,iso(a[j+2][0]+Q),bt,iso(a[k][0]+Q),iso(a[k][0]+5*Q),str(p),str(ar),str(ak),str(lo),str(hi),classification(points,direction),str(quality),sid,source,dataset_sha,POLICY,digest(bars),digest(bars[-1]))
def retest(s,b):
 t,o,h,l,c=vals(b);lo,hi=F(s.low),F(s.high)
 d=(hi-l)/(hi-lo) if s.direction=='LONG' else (h-lo)/(hi-lo)
 if not 0<=d<=F(3,10):return False,'NO_TOUCH_OR_DEPTH',None
 if not (c>o and c>hi if s.direction=='LONG' else c<o and c<lo):return False,'DIRECTION_OR_CLOSE',None
 body=abs(c-o)
 if not body or not h>l or body/(h-l)<F(1,5):return False,'DOJI',None
 if max(h-max(o,c),min(o,c)-l)>3*body:return False,'WICK',None
 return True,'RETEST_VALID',str(1-d)
def scan_retest(s,b):return retest(s,b)
def direct_retest(s,b):return retest(s,b)
def score(metrics,penalty):
 names=('trend_strength','structure_quality','retest_quality','candle_quality','ema_alignment','atr_normalized')
 if set(metrics)!=set(names):raise ValueError('metric schema')
 v=[F(str(metrics[k])) for k in names];p=F(str(penalty))
 if any(not 0<=n<=1 for n in v) or not 0<=p<=1:raise ValueError('metric range')
 s=sum(v)*100/len(v)*p
 return str(s),'A' if s>=80 else 'B' if s>=60 else 'C' if s>=40 else 'D'
class Journal:
 def __init__(self,path):
  self.db=sqlite3.connect(path,isolation_level=None)
  self.db.execute('PRAGMA synchronous=FULL')
  self.db.executescript('CREATE TABLE IF NOT EXISTS setups(scope TEXT,id TEXT,snapshot TEXT,state TEXT,last INTEGER,PRIMARY KEY(scope,id));CREATE TABLE IF NOT EXISTS events(scope TEXT,id TEXT,t INTEGER,payload TEXT,PRIMARY KEY(scope,id,t));CREATE TABLE IF NOT EXISTS outbox(scope TEXT,id TEXT,payload TEXT,PRIMARY KEY(scope,id));CREATE TABLE IF NOT EXISTS conflicts(scope TEXT,id TEXT,reason TEXT,PRIMARY KEY(scope,id));')
 def add(self,scope,s):
  x=json.dumps(asdict(s),sort_keys=True)
  self.db.execute('BEGIN IMMEDIATE')
  try:
   old=self.db.execute('SELECT snapshot FROM setups WHERE scope=? AND id=?',(scope,s.setup_id)).fetchone()
   if old and old[0]!=x:raise ValueError('snapshot conflict')
   if not old:self.db.execute('INSERT INTO setups VALUES (?,?,?,?,?)',(scope,s.setup_id,x,'WAIT_RETEST',ts(s.breakout_time)))
   self.db.commit()
  except: self.db.rollback();raise
 def state(self,scope,sid):return self.db.execute('SELECT state,last FROM setups WHERE scope=? AND id=?',(scope,sid)).fetchone()
 def step(self,scope,sid,b,*,decision_at,gate=None):
  # gate is explicit supplied research-only result, not broker permission
  self.db.execute('BEGIN IMMEDIATE')
  try:
   x,state,last=self.db.execute('SELECT snapshot,state,last FROM setups WHERE scope=? AND id=?',(scope,sid)).fetchone();s=Snapshot(**json.loads(x))
   if self.db.execute('SELECT 1 FROM conflicts WHERE scope=? AND id=?',(scope,sid)).fetchone():self.db.commit();return 'BLOCKED_CONFLICT'
   try:t=ts(b['time'])
   except Exception:t=last+Q;b={'time':iso(t),'invalid':True}
   if decision_at<t+Q: self.db.commit();return 'NOT_CLOSED'
   if t==ts(s.breakout_time):
    if digest(b)!=s.breakout_bar_sha:
     self.db.execute('INSERT INTO conflicts VALUES (?,?,?)',(scope,sid,'CONFLICTING_BREAKOUT'));self.db.commit();return 'BLOCKED_CONFLICT'
    self.db.commit();return 'DUPLICATE_BREAKOUT'
   old=self.db.execute('SELECT payload FROM events WHERE scope=? AND id=? AND t=?',(scope,sid,t)).fetchone();event_hash=digest(b)
   if old:
    if json.loads(old[0])['bar_sha']!=event_hash:
     self.db.execute('INSERT INTO conflicts VALUES (?,?,?)',(scope,sid,'CONFLICTING_BAR'));self.db.commit();return 'BLOCKED_CONFLICT'
    self.db.commit();return 'DUPLICATE'
   if state!='WAIT_RETEST':self.db.commit();return state
   reason='WAIT';qual=None
   if t!=last+Q:state='UNKNOWN';reason='GAP_OR_OUT_OF_ORDER'
   else:
    try:_,o,h,l,c=vals(b)
    except Exception:state='UNKNOWN';reason='INVALID_BAR'
    else:
     if c<F(s.low) if s.direction=='LONG' else c>F(s.high):state='INVALIDATED';reason='STRUCTURE_CROSS'
     else:
      ok,reason,qual=retest(s,b)
      if ok:state='CONSUMED'
      elif t==ts(s.breakout_time)+4*Q:state='EXPIRED'
   event={'bar_sha':event_hash,'bar':b,'state':state,'reason':reason,'retest_quality':qual,'known_at':iso(t+Q),'evaluated_at':iso(decision_at),'gate':gate}
   if state=='CONSUMED':
    # Reject missing/ambiguous indicators and evidence; still consume.
    candidate=None
    if gate and gate.get('status')=='PASS':
     try:
      m=dict(gate['metrics']);m['structure_quality']=s.structure_quality;m['retest_quality']=qual
      sc,gr=score(m,gate['pattern_quality']);ac=F(str(gate['atr_confirmation']))
      e20,e50=F(str(gate['ema20'])),F(str(gate['ema50']))
      if min(ac,e20,e50)<=0:raise ValueError('indicators')
      if gr in ('A','B'):candidate={'schema':'algin-signal-v2-prototype','snapshot':asdict(s),'confirmation':b,'confirmation_closed_at':iso(t+Q),'decision_time':iso(decision_at),'signal_timestamp':iso(decision_at),'atr_confirmation':str(ac),'ema20':str(e20),'ema50':str(e50),'metrics':m,'pattern_quality':str(gate['pattern_quality']),'score':sc,'grade':gr,'setup_id':sid,'instrument':s.instrument,'direction':s.direction,'structure_level':s.low if s.direction=='LONG' else s.high,'reason_code':'STRUCTURAL_RETEST_CONFIRMED','risk_status':'NOT_EVALUATED_UNRECONCILED','authorization':False,'research_only':True,'confirmation_history_sha':gate['history_sha']}
      else:event['denial']='GRADE_'+gr
     except (ValueError,KeyError,ZeroDivisionError,TypeError):event['denial']='INVALID_GATE_EVIDENCE'
    else:event['denial']=gate.get('status','UNKNOWN') if gate else 'GATE_UNKNOWN'
    if candidate:self.db.execute('INSERT INTO outbox VALUES (?,?,?)',(scope,sid,json.dumps(candidate,sort_keys=True)))
   self.db.execute('INSERT INTO events VALUES (?,?,?,?)',(scope,sid,t,json.dumps(event,sort_keys=True)))
   self.db.execute('UPDATE setups SET state=?,last=? WHERE scope=? AND id=?',(state,t,scope,sid));self.db.commit();return state
  except: self.db.rollback();raise
 def candidate(self,scope,sid):
  # outbox is research event, not order; conflict blocks consumption
  if self.db.execute('SELECT 1 FROM conflicts WHERE scope=? AND id=?',(scope,sid)).fetchone():return None
  r=self.db.execute('SELECT payload FROM outbox WHERE scope=? AND id=?',(scope,sid)).fetchone();return json.loads(r[0]) if r else None

def arbitrate(candidates):
 latest={}
 for x in candidates:
  d=x['direction'];key=(ts(x['snapshot']['breakout_time']),x['setup_id'])
  if d not in latest or key>(ts(latest[d]['snapshot']['breakout_time']),latest[d]['setup_id']):latest[d]=x
 if not latest:return None
 return max(latest.values(),key=lambda x:(F(x['score']),x['direction']=='LONG'))
