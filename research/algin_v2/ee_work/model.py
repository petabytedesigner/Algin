"""Isolated research chronology model, EUR/USD USD, fixed precomputed plans.
No network, no broker, no claims of actual fills. F owns financial ledger."""
from datetime import datetime,timedelta,timezone
from decimal import Decimal as D,localcontext,ROUND_CEILING,ROUND_FLOOR
from dataclasses import dataclass,asdict
from itertools import groupby
import json,hashlib,copy
PIP=D('.0001')
def d(x):
 if isinstance(x,bool):raise ValueError('boolean')
 v=D(str(x))
 if not v.is_finite():raise ValueError('nonfinite')
 return v
def utc(x):
 if isinstance(x,str):x=datetime.fromisoformat(x.replace('Z','+00:00'))
 if not isinstance(x,datetime) or x.utcoffset()!=timedelta(0):raise ValueError('UTC required')
 return x.astimezone(timezone.utc)
def iso(x):return utc(x).isoformat()
def ser(x):return json.loads(json.dumps(x,sort_keys=True,default=lambda x:x.isoformat() if isinstance(x,datetime) else str(x),allow_nan=False))
def hashof(x):return hashlib.sha256(json.dumps(ser(x),sort_keys=True,separators=(',',':')).encode()).hexdigest()
@dataclass(frozen=True)
class Policy:
 latency_ms:int=1000; max_quote_gap_seconds:int=20; spread_cap_pips:str='2.5'; entry_slip_pips:str='1'; exit_slip_pips:str='1'; commission_per_side:str='1'; rollover_debit:str='1'; variable_cost_per_unit_side:str='0'; max_rollovers:int=2; margin_rate:str='.02'; price_step:str='.00001'
def modeled_entry(bid, ask, direction, policy):
 long=direction=='LONG'
 return (ask+d(policy.entry_slip_pips)*PIP if long else bid-d(policy.entry_slip_pips)*PIP).quantize(d(policy.price_step),rounding=ROUND_CEILING if long else ROUND_FLOOR)

def modeled_exit(bid, ask, direction, stop, target, policy):
 long=direction=='LONG';ex=bid if long else ask
 sl=ex<=stop if long else ex>=stop;tp=ex>=target if long else ex<=target
 if not (sl or tp):return None
 price=(ex+(-1 if long else 1)*d(policy.exit_slip_pips)*PIP).quantize(d(policy.price_step),rounding=ROUND_FLOOR if long else ROUND_CEILING) if sl else target
 return ('SL' if sl else 'TP',price)

def modeled_fee(units, policy):
 return d(policy.commission_per_side)+d(policy.variable_cost_per_unit_side)*units

def replay(candidates,quotes,rollovers=(),gaps=(),*,policy=Policy(),initial_balance='10000'):
 """Chronology over independent streams; ordinal preserves tie ordering.
 Inputs explicitly synthetic or research. Model assumes a single position,
 gross target at specified limit, no BE/partial (J). No source patching."""
 with localcontext() as ctx:
  ctx.prec=40
  return _replay(candidates,quotes,rollovers,gaps,policy,d(initial_balance))
def _replay(candidates,quotes,rollovers,gaps,p,balance):
 if any(type(x) is not int or x<0 for x in (p.latency_ms,p.max_quote_gap_seconds,p.max_rollovers)) or p.max_quote_gap_seconds==0 or balance<=0:raise ValueError('policy')
 esc,xsc,cap,fee,fin,var,mr,step=map(d,(p.entry_slip_pips,p.exit_slip_pips,p.spread_cap_pips,p.commission_per_side,p.rollover_debit,p.variable_cost_per_unit_side,p.margin_rate,p.price_step))
 if min(esc,xsc,fee,fin,var)<0 or min(cap,mr,step)<=0 or mr>1:raise ValueError('policy')
 # validate order per input stream, never sort quotes or infer ordinal
 streams=[]; seen=set();last=None
 for c in candidates:
  t=utc(c['decision']);k=c['id']
  if not isinstance(k,str) or not k or k in seen or (last is not None and t<last):raise ValueError('candidate ordering')
  seen.add(k);last=t;streams.append((t,2,len(streams),'SIGNAL',c))
 last=None
 for q in quotes:
  t=utc(q['time']);o=q['ordinal']
  if type(o) is not int or o<0 or (last is not None and (t,o)<=last):raise ValueError('quote order/ordinal')
  last=(t,o);streams.append((t,3,o,'QUOTE',q))
 for kind,priority,items in [('ROLLOVER',0,rollovers),('GAP',1,gaps)]:
  last=None
  for t in items:
   t=utc(t)
   if last is not None and t<=last:raise ValueError('event order')
   last=t;streams.append((t,priority,0,kind,None))
 # only merge known events (not prices). same-time source priority documented.
 streams.sort(key=lambda x:(x[0],x[1],x[2]))
 events=[];pos=None;pending=None;halt=None;last_quote=None;results={};last_good=None;start=balance;excluded=[];event_seq=0
 def log(t,kind,**kw):
  nonlocal event_seq
  event_seq+=1;events.append(ser(dict(seq=event_seq,time=iso(t),event=kind,**kw)))
 def finish(t,ident,status,**data):
  results[ident]=ser(dict(status=status,**data));log(t,status,id=ident,**data)
 def snapshot(t,bid,ask,ordinal):
  nonlocal last_good
  ex=bid if pos and pos['direction']=='LONG' else ask
  unreal=(ex-pos['entry'])*pos['units']*(1 if pos['direction']=='LONG' else -1) if pos else D(0)
  nav=balance+unreal;margin=pos['units']*mr*ask if pos else D(0)
  return dict(time=iso(t),ordinal=ordinal,balance=balance,nav=nav,margin=margin,position=copy.deepcopy(pos),bid=bid,ask=ask)
 def stop_unknown(t,reason,**data):
  nonlocal halt
  if halt is None:
   halt=dict(time=iso(t),reason=reason,observed=ser(data))
   if pos:finish(t,pos['id'],'UNRESOLVED_POSITION',reason=reason)
   if pending:finish(t,pending['id'],'UNRESOLVED_PENDING',reason=reason)
   log(t,'HALT_UNKNOWN',reason=reason,**data)
 for t,group in groupby(streams,key=lambda x:x[0]):
  group=list(group)
  # expiry before any same-time event, even if first matching quote arrives later.
  if pending and not halt:
   deadline=min(pending['expires'],pending['ready']+timedelta(seconds=p.max_quote_gap_seconds))
   if t>=pending['expires'] or t>pending['ready']+timedelta(seconds=p.max_quote_gap_seconds):
    finish(deadline,pending['id'],'NO_ENTRY_EXPIRED' if pending['expires']<=pending['ready']+timedelta(seconds=p.max_quote_gap_seconds) else 'NO_ENTRY_STALE_QUOTE')
    pending=None
  for _,_,ordinal,kind,item in group:
   if halt:
    if kind=='SIGNAL':finish(t,item['id'],'EXCLUDED_AFTER_HALT',reason=halt['reason'])
    else:excluded.append((iso(t),kind,ordinal))
    continue
   if kind=='GAP':
    if pos or pending:stop_unknown(t,'SOURCE_GAP')
    else:log(t,'GAP_FLAT')
    last_quote=None;continue
   if kind=='ROLLOVER':
    if pos:
     if last_quote is None or (t-last_quote).total_seconds()>p.max_quote_gap_seconds:stop_unknown(t,'QUOTE_GAP_BEFORE_ROLLOVER');continue
     if pos['rollovers']>=p.max_rollovers:stop_unknown(t,'FINANCING_HORIZON_EXCEEDED');continue
     pos['rollovers']+=1;balance-=fin;pos['financing']+=fin
     log(t,'FINANCING_DEBIT',id=pos['id'],amount=fin,balance=balance)
     # Do not re-mark using old/future price. Debit is known; margin check on next valid quote.
    continue
   if kind=='SIGNAL':
    c=item;ident=c['id'];expiry=utc(c['expires'])
    if expiry<=t:finish(t,ident,'NO_ENTRY_EXPIRED');continue
    if pos or pending:finish(t,ident,'NO_ENTRY_POSITION_OR_PENDING');continue
    if c.get('gate')!='RESEARCH_PREVIEW':finish(t,ident,'NO_ENTRY_GATE');continue
    if c['direction'] not in ('LONG','SHORT'):raise ValueError('direction')
    units,stop,target,bound,budget=map(d,(c['units'],c['stop'],c['target'],c['bound'],c['budget']))
    if min(units,stop,target,bound,budget)<=0 or units!=units.to_integral_value() or not (stop<bound<target if c['direction']=='LONG' else target<bound<stop):raise ValueError('plan')
    pending={**c,'ready':t+timedelta(milliseconds=p.latency_ms),'expires':expiry,'units':units,'stop':stop,'target':target,'bound':bound,'budget':budget}
    log(t,'WAIT_ENTRY',id=ident,decision=iso(t),ready_at=iso(pending['ready']),expires=iso(expiry))
    continue
   q=item
   try:bid,ask=d(q['bid']),d(q['ask'])
   except (ValueError,KeyError,TypeError,ArithmeticError):bid=ask=D(0)
   if q.get('quality')!='RESEARCH_VALID' or not 0<bid<ask:
    if pos:stop_unknown(t,'UNUSABLE_QUOTE',ordinal=ordinal)
    elif pending:finish(t,pending['id'],'NO_ENTRY_UNUSABLE_QUOTE');pending=None
    else:log(t,'UNUSABLE_QUOTE_FLAT',ordinal=ordinal)
    last_quote=None;continue
   if pos and (last_quote is None or (t-last_quote).total_seconds()>p.max_quote_gap_seconds):
    stop_unknown(t,'QUOTE_GAP',ordinal=ordinal,bid=bid,ask=ask);continue
   last_quote=t
   if pos:
    mark=snapshot(t,bid,ask,ordinal)
    if mark['nav']<mark['margin']:
     stop_unknown(t,'MARGIN_DEFICIT',mark=mark);continue
    last_good=ser(mark)
    long=pos['direction']=='LONG';ex=bid if long else ask
    exit_result=modeled_exit(bid,ask,pos['direction'],pos['stop'],pos['target'],p)
    if exit_result is not None:
     # SL uses next executable quote, not the SL price. TP at limit (no positive price improvement).
     exit_kind,price=exit_result
     if price<=0:stop_unknown(t,'INVALID_EXIT',ordinal=ordinal);continue
     exit_fee=modeled_fee(pos['units'],p);gross=(price-pos['entry'])*pos['units']*(1 if long else -1);balance+=gross-exit_fee
     net=gross-pos['entry_fee']-exit_fee-pos['financing'];ident=pos['id']
     finish(t,ident,'RESOLVED_MODELED',exit=exit_kind,exit_price=price,entry_price=pos['entry'],gross=gross,net=net,financing=pos['financing'],fees=pos['entry_fee']+exit_fee,units=pos['units'],risk_budget=pos['budget'],ordinal=ordinal,balance=balance)
     pos=None;last_good=ser(snapshot(t,bid,ask,ordinal))
    continue # no reuse of an exit quote for a new position
   last_good=ser(snapshot(t,bid,ask,ordinal))
   if not pending or t<pending['ready']:continue
   c=pending;pending=None;ident=c['id'];long=c['direction']=='LONG'
   # Gate evidence must cover execution instant; no reuse of decision-only session/news/account receipt.
   if q.get('entry_gate')!='RESEARCH_CLEAR':finish(t,ident,'NO_ENTRY_GATE_AT_FILL',ordinal=ordinal);continue
   if (ask-bid)/PIP>cap:finish(t,ident,'NO_ENTRY_SPREAD',ordinal=ordinal);continue
   entry=modeled_entry(bid,ask,c['direction'],p)
   if entry>c['bound'] if long else entry<c['bound']:finish(t,ident,'NO_ENTRY_PRICE_BOUND',ordinal=ordinal);continue
   if not (c['stop']<entry<c['target'] if long else c['target']<entry<c['stop']):finish(t,ident,'NO_ENTRY_PROTECTION',ordinal=ordinal);continue
   ex=bid if long else ask
   if ex<=c['stop'] if long else ex>=c['stop']:finish(t,ident,'NO_ENTRY_STOP_ALREADY_CROSSED',ordinal=ordinal);continue
   entry_fee=modeled_fee(c['units'],p);nominal=(abs(entry-c['stop'])+xsc*PIP)*c['units']+2*entry_fee+p.max_rollovers*fin
   if nominal>c['budget']:finish(t,ident,'NO_ENTRY_RISK_BUDGET',ordinal=ordinal);continue
   # Conservative initial NAV/margin check; E's actual risk and margin reservation must be provided by the adapter.
   unreal=(ex-entry)*c['units']*(1 if long else -1);margin=c['units']*mr*ask
   if balance-entry_fee+unreal<margin:finish(t,ident,'NO_ENTRY_MARGIN',ordinal=ordinal);continue
   balance-=entry_fee;pos=dict(id=ident,direction=c['direction'],entry=entry,entry_time=iso(t),units=c['units'],stop=c['stop'],target=c['target'],entry_fee=entry_fee,financing=D(0),rollovers=0,budget=c['budget'])
   log(t,'ENTRY_MODELED',id=ident,ready_at=iso(c['ready']),entry=entry,ordinal=ordinal,nominal_risk=nominal)
   last_good=ser(snapshot(t,bid,ask,ordinal))
 if not halt:
  if pos:stop_unknown(streams[-1][0],'END_WITH_OPEN_POSITION')
  elif pending:finish(streams[-1][0],pending['id'],'NO_ENTRY_NO_QUOTE',expires=iso(pending['expires']))
 return ser(dict(policy=asdict(p),input_sha=hashof([candidates,quotes,rollovers,gaps,str(start)]),events=events,results=results,halt=halt,last_verified_mark=last_good,known_balance=balance,remaining_position=pos,remaining_events_excluded=len(excluded),excluded_events=excluded,research_only=True,broker_verified=False,entry_allowed=False))
