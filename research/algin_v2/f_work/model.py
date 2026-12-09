"""Offline F event projection; EUR/USD USD, single trade, synthetic evidence only.
SQLite journal is a crash-boundary demonstration, NOT broker transport or production storage.
"""
import sqlite3, json, hashlib, copy
from datetime import datetime, timedelta, timezone
from decimal import Decimal as D, localcontext

def require(ok, why):
 if not ok: raise ValueError(why)
def money(x):
 require(isinstance(x,(str,int,D)) and not isinstance(x,bool),'decimal required')
 v=D(x);require(v.is_finite() and abs(v.adjusted())<=20 and v.as_tuple().exponent>=-12,'money range');return v
def pos(x):
 v=money(x);require(v>0,'positive required');return v
def nonneg(x):
 v=money(x);require(v>=0,'nonnegative required');return v
def utc(x):
 t=datetime.fromisoformat(x.replace('Z','+00:00'));require(t.utcoffset()==timedelta(0),'UTC required');return t
def ident(x):
 require(isinstance(x,str) and 0<len(x)<=128,'identity');return x
def encode(x):
 return json.dumps(x,sort_keys=True,separators=(',',':'),default=str,allow_nan=False)
def digest(x):return hashlib.sha256(encode(x).encode()).hexdigest()
def initial():
 return dict(time=None,day=None,day_start_nav=None,day_source=None,balance=D(0),daily_loss=D(0),peak=None,streak=0,candles={},attempts={},trade=None,txids=set(),mark=None,last_mark_key=None,halt=None,postings=[],closed=[],funding=D(0),trade_net=D(0),posted_total=D(0))
def active(s):
 return [v for v in s['attempts'].values() if v['status'] not in ('REJECTED','CANCELLED','CLOSED')]
def valid_mark(s,t):
 m=s['mark'];return m is not None and timedelta(0)<=t-utc(m['time'])<=timedelta(seconds=20)
def value(s,t):
 if s['halt'] or any(a['status'] in ('UNKNOWN','IN_FLIGHT') for a in active(s)):return None,None
 p=s['trade']
 if not p:return s['balance'],D(0)
 if not valid_mark(s,t):return None,None
 m=s['mark'];ex=m['bid'] if p['direction']=='LONG' else m['ask']
 u=(ex-p['entry'])*p['units']*(1 if p['direction']=='LONG' else -1)
 return s['balance']+u,p['units']*m['ask']*p['rate']
def snap(s):
 nav,margin=value(s,utc(s['time']))
 return dict(time=s['time'],day=s['day'],balance=s['balance'],nav=nav,margin_used=margin,day_start_nav=s['day_start_nav'],day_source=s['day_source'],daily_loss=s['daily_loss'] if s['day_start_nav'] is not None else None,peak_nav=s['peak'],loss_streak=s['streak'],reserved_risk=sum((a['risk'] for a in active(s)),D(0)),reserved_margin=sum((a['margin'] for a in active(s) if a['status']!='FILLED'),D(0)),blocked=bool(s['halt'] or active(s) or nav is None or s['day_start_nav'] is None or nav<=0 or nav<margin),attempts=copy.deepcopy(s['attempts']),candles=copy.deepcopy(s['candles']),trade=copy.deepcopy(s['trade']),halt=s['halt'],postings=copy.deepcopy(s['postings']),closed=copy.deepcopy(s['closed']),funding=s['funding'],trade_net=s['trade_net'],research_only=True,broker_verified=False)
def post(s,e,delta,kind):
 s['balance']+=delta;s['posted_total']+=delta
 if kind=='FUNDING':s['funding']+=delta
 else:
  s['trade_net']+=delta;s['daily_loss']+=max(D(0),-delta)
 s['postings'].append(dict(event=e['id'],tx=e['tx'],time=e['time'],kind=kind,delta=delta,balance=s['balance']))
def tx(s,e):
 require(e.get('evidence')=='SYNTHETIC_TRANSACTION','explicit transaction evidence')
 k=ident(e['tx']);require(k not in s['txids'],'duplicate transaction');s['txids'].add(k)
def a_match(s,e):
 a=s['attempts'][e['attempt']];require(a['intent']==e['intent'] and a['request_hash']==e['request_hash'],'intent identity mismatch');return a
def apply(s,e):
 with localcontext() as ctx:
  ctx.prec=60
  _apply(s,e)
def _apply(s,e):
 t=utc(e['time']);k=e['kind'];ident(e['id'])
 require(s['time'] is None or t>=utc(s['time']),'time regression')
 if k=='START':
  require(s['time'] is None,'duplicate start');s['balance']=pos(e['balance']);s['day']=str(t.date());s['day_start_nav']=s['balance'];s['day_source']='BASELINE_FLAT';s['peak']=s['balance']
 else:
  require(s['time'] is not None,'missing start')
  if k=='DAY':
   require(t.hour==t.minute==t.second==t.microsecond==0 and t.date()==datetime.fromisoformat(s['day']).date()+timedelta(days=1),'exact consecutive UTC boundary')
   nav,_=value(s,t);s['day']=str(t.date());s['day_start_nav']=nav;s['day_source']='UNKNOWN' if nav is None else ('LAST_CAUSAL_MARK' if s['trade'] else 'FLAT_BALANCE');s['daily_loss']=D(0)
  else:require(str(t.date())==s['day'],'missing DAY boundary')
  if k=='OBSERVE':
   require(not s['halt'],'halted');c=ident(e['candle']);require(c not in s['candles'],'duplicate candle');s['candles'][c]={'status':'OBSERVED'}
  elif k=='DECIDE_NO_ORDER':
   c=s['candles'][e['candle']];require(c['status']=='OBSERVED','candle state');c.update(status='DECIDED_NO_ORDER',reason=ident(e['reason']))
  elif k=='RESERVE':
   c=s['candles'][e['candle']];require(c['status']=='OBSERVED' and not active(s) and not s['halt'] and s['day_start_nav'] is not None,'blocked reservation')
   a,i=ident(e['attempt']),ident(e['intent']);require(a not in s['attempts'] and all(x['intent']!=i for x in s['attempts'].values()),'identity reuse')
   rh=e['request_hash'];require(isinstance(rh,str) and len(rh)==64 and all(ch in '0123456789abcdef' for ch in rh),'hash')
   risk,margin,units=pos(e['risk']),pos(e['margin']),pos(e['units']);require(units==units.to_integral_value() and e['direction'] in ('LONG','SHORT'),'units/direction')
   require(s['balance']>0 and margin<=s['balance'],'margin reservation')
   s['attempts'][a]=dict(intent=i,request_hash=rh,risk=risk,margin=margin,units=units,direction=e['direction'],status='PREPARED',candle=e['candle'])
   c.update(status='RESERVED',attempt=a)
  elif k in ('IN_FLIGHT','UNKNOWN'):
   a=a_match(s,e);require(a['status'] in (('PREPARED',) if k=='IN_FLIGHT' else ('PREPARED','IN_FLIGHT','UNKNOWN')),'transition');a['status']=k
  elif k in ('REJECTED','CANCELLED'):
   a=a_match(s,e);require(a['status'] in ('IN_FLIGHT','UNKNOWN'),'terminal proof required');tx(s,e);a['status']=k;s['candles'][a['candle']]['status']='DECIDED_'+k
  elif k=='OPEN':
   a=a_match(s,e);require(a['status'] in ('IN_FLIGHT','UNKNOWN') and s['trade'] is None and not s['halt'],'open state');tx(s,e)
   units=pos(e['units']);rate=pos(e['margin_rate']);require(units<=a['units'] and units==a['units'] and rate<=1,'full fill only; partial opening unresolved')
   price=pos(e['price']);fee=nonneg(e['fee']);a['status']='FILLED';s['candles'][a['candle']]['status']='DECIDED_FILLED'
   s['trade']=dict(id=ident(e['trade']),attempt=e['attempt'],units=units,entry=price,rate=rate,direction=a['direction'],net=-fee)
   s['mark']=None;post(s,e,-fee,'ENTRY_FEE')
  elif k in ('REDUCE','FINANCING'):
   p=s['trade'];require(p is not None and p['id']==e['trade'] and p['attempt']==e['attempt'] and not s['halt'],'trade identity/state');a_match(s,e);tx(s,e)
   if k=='FINANCING':
    delta=money(e['amount']);p['net']+=delta;post(s,e,delta,'FINANCING')
   else:
    units=pos(e['units']);price=pos(e['price']);fee=nonneg(e['fee']);require(units<=p['units'] and units==units.to_integral_value(),'excess reduction')
    gross=(price-p['entry'])*units*(1 if p['direction']=='LONG' else -1);require(gross==money(e['gross']),'gross mismatch')
    delta=gross-fee;p['net']+=delta;p['units']-=units;post(s,e,delta,'EXIT_NET')
    if not p['units']:
     net=p['net'];s['closed'].append(dict(trade=p['id'],tx=e['tx'],net=net))
     s['streak']=s['streak']+1 if net<0 else (0 if net>0 else s['streak'])
     s['attempts'][p['attempt']]['status']='CLOSED';s['trade']=None;s['mark']=None
  elif k=='MARK':
   require(not s['halt'],'halted');bid,ask=pos(e['bid']),pos(e['ask']);require(bid<ask,'quote')
   o=e['ordinal'];require(type(o) is int and o>=0,'ordinal')
   if s['last_mark_key']:require((t,o)>s['last_mark_key'],'mark ordering')
   s['last_mark_key']=(t,o)
   m=dict(time=e['time'],bid=bid,ask=ask,ordinal=o);prev=s['mark'];s['mark']=m
   nav,margin=value(s,t)
   if nav is not None and nav<margin:s['mark']=prev;s['halt']='MARGIN_DEFICIT'
  elif k=='HALT':
   require(not s['halt'],'already halted');s['halt']=ident(e['reason'])
   for a in active(s):
    if a['status'] in ('PREPARED','IN_FLIGHT'):a['status']='UNKNOWN'
  elif k=='FUNDING':
   require(not active(s) and not s['halt'],'funding only flat baseline');tx(s,e);post(s,e,money(e['amount']),'FUNDING');s['halt']='FUNDING_REBASE_REQUIRED'
  elif k!='DAY':raise ValueError('unknown event')
 s['time']=e['time']
 nav,margin=value(s,t)
 if nav is not None and nav<margin:s['halt']='MARGIN_DEFICIT';nav=None
 if nav is not None:s['peak']=max(s['peak'],nav)
 require(s['balance']==s['posted_total']+s.get('baseline',s['balance'] if k=='START' else D(0)),'cash invariant')
 if k=='START':s['baseline']=s['balance']
class Journal:
 def __init__(self,path):
  self.db=sqlite3.connect(path,isolation_level=None);self.db.execute('PRAGMA synchronous=FULL');self.db.execute('CREATE TABLE IF NOT EXISTS events(seq INTEGER PRIMARY KEY,id TEXT UNIQUE,body TEXT NOT NULL,hash TEXT NOT NULL)')
 def close(self):self.db.close()
 def load(self):
  s=initial();h='0'*64;seq=0
  for n,i,b,hh in self.db.execute('SELECT seq,id,body,hash FROM events ORDER BY seq'):
   e=json.loads(b);require(n==seq+1 and i==e['id'] and hh==digest([h,n,e]),'journal integrity');apply(s,e);seq=n;h=hh
  return s,seq,h
 def append(self,e,*,fail_before_commit=False,before_commit=None):
  self.db.execute('BEGIN IMMEDIATE')
  try:
   s,n,h=self.load();body=encode(e)
   old=self.db.execute('SELECT body FROM events WHERE id=?',(e['id'],)).fetchone()
   if old:
    require(old[0]==body,'conflicting duplicate');self.db.execute('COMMIT');return snap(s)
   apply(s,json.loads(body));self.db.execute('INSERT INTO events VALUES(?,?,?,?)',(n+1,e['id'],body,digest([h,n+1,json.loads(body)])))
   if before_commit:before_commit()
   if fail_before_commit:raise RuntimeError('injected interruption')
   self.db.execute('COMMIT');return snap(s)
  except BaseException:
   self.db.execute('ROLLBACK');raise
 def snapshot(self):return snap(self.load()[0])
 def recover(self):
  s=self.load()[0];return [dict(attempt=k,intent=a['intent'],request_hash=a['request_hash'],status=a['status'],risk=a['risk'],margin=a['margin'],action='RECONCILE_ONLY_NO_RESEND') for k,a in s['attempts'].items() if a['status'] in ('PREPARED','IN_FLIGHT','UNKNOWN','FILLED')]
