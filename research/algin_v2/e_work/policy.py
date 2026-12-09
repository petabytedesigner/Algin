"""E research-only reference. No order transport, live data, or credentials."""
from dataclasses import dataclass,asdict,replace
from decimal import Decimal as D, localcontext, ROUND_DOWN, ROUND_FLOOR, ROUND_CEILING
from datetime import datetime,timedelta,timezone,time
from zoneinfo import ZoneInfo
from types import SimpleNamespace
from fractions import Fraction
import hashlib,json
from risk.trade_plan import TradePlanner,RiskPolicy,PlanRejected,AccountFunds,InstrumentRules,QuoteConversions,ExposureBook,LossState
POLICY={
 'version':'algin-v2-E-prototype-1','signal_ttl_seconds':1800,'quote_max_seconds':20,'account_max_seconds':20,
 'session_required':True,'sessions':[('London','Europe/London','08:00','17:00'),('New York','America/New_York','08:00','17:00'),('Asia','Asia/Tokyo','09:00','18:00')],
 'weekly':('America/New_York','Sunday 17:00','Friday 17:00'),
 'spread_max_pips':'2.5','news_profiles':{'RESEARCH_OFF':{'mode':'OFF','before':10,'after':10},'RESEARCH_STRICT_10':{'mode':'STRICT','before':10,'after':10},'RESEARCH_MASK_10':{'mode':'MASK_ONLY','before':10,'after':10},'OPERATIVE_OFF_30':{'mode':'OFF','before':30,'after':30}},
 'risk':{k:str(v) if isinstance(v,D) else v for k,v in asdict(RiskPolicy()).items()},
 'gate_order':['CONTEXT','CANDLE','SIGNAL_TIME','GRADE','SESSION','NEWS','QUOTE','TRADEABILITY','ACCOUNT_FRESHNESS','RECONCILIATION','COST_RISK_PLAN'],
 'orders_enabled':False}
def canonical(x):
 return json.dumps(x,sort_keys=True,separators=(',',':'),default=lambda v:v.isoformat() if isinstance(v,datetime) else str(v),allow_nan=False)
def sha(x):return hashlib.sha256(canonical(x).encode()).hexdigest()
POLICY_SHA=sha(POLICY)
def utc(t):
 if isinstance(t,str):t=datetime.fromisoformat(t.replace('Z','+00:00'))
 if not isinstance(t,datetime) or t.utcoffset()!=timedelta(0):raise ValueError('explicit UTC')
 return t.astimezone(timezone.utc)
def dec(x):
 if isinstance(x,bool):raise ValueError('boolean')
 r=D(str(x))
 if not r.is_finite():raise ValueError('finite')
 return r
def ratio(x,direction=ROUND_CEILING):
 f=Fraction(str(x))
 with localcontext() as ctx:
  ctx.prec=40;ctx.rounding=direction
  return D(f.numerator)/D(f.denominator)
def session(t,required=True):
 t=utc(t);ny=t.astimezone(ZoneInfo('America/New_York'))
 if ny.weekday()==5 or ny.weekday()==6 and ny.time()<time(17) or ny.weekday()==4 and ny.time()>=time(17):return False,None
 for label,zone,a,b in POLICY['sessions']:
  if time.fromisoformat(a)<=t.astimezone(ZoneInfo(zone)).time()<time.fromisoformat(b):return True,label
 return not required,None
def news(t,profile,n):
 p=POLICY['news_profiles'][profile];t=utc(t)
 if p['mode']=='OFF':return 'NEWS_OFF',True
 # C masks are never strict clearance. Coverage receipt validated by upstream (synthetic here).
 if any(utc(a)<=t<utc(b) for a,b in n.get('windows',[])):return 'NEWS_WINDOW',False
 if p['mode']=='MASK_ONLY':return 'NEWS_MASK_NO_CLEARANCE',False
 # verified coverage includes EUR and USD and the full relevant time range
 if n.get('verified') is not True or n.get('point_in_time') is not True or n.get('known_at') is None:return 'NEWS_UNKNOWN',False
 if utc(n['known_at'])>t or n.get('unresolved') is not False or not {'EUR','USD'}<=set(n.get('currencies',[])):return 'NEWS_UNKNOWN',False
 if utc(n['coverage_start'])>t-timedelta(minutes=p['after']) or utc(n['coverage_end'])<=t+timedelta(minutes=p['before']):return 'NEWS_UNKNOWN',False
 return 'NEWS_CLEAR_SYNTHETIC',True
def evaluate(req):
 # Exact same normalized request and version in replay and observation fixture.
 evidence=canonical(req);base={'policy_sha':POLICY_SHA,'request_sha':hashlib.sha256(evidence.encode()).hexdigest(),'request':json.loads(evidence),'entry_allowed':False,'research_only':True}
 def deny(code,**extra):return dict(base,status='BLOCKED',first_reason=code,**extra)
 try:
  with localcontext() as ctx:
   ctx.prec=40
   historical=req.get('mode')=='HISTORICAL_RESEARCH'
   if req.get('instrument')!='EUR_USD' or req.get('profile') not in POLICY['news_profiles'] or req.get('mode') not in ('SYNTHETIC_RESEARCH','HISTORICAL_RESEARCH') or req.get('profile')=='OPERATIVE_OFF_30':return deny('CONTEXT_INVALID')
   if historical and (req.get('clock_assumption')!='MT5_UTC_CANDIDATE_EUROPE_HELSINKI' or req.get('broker_verified') is not False):return deny('CONTEXT_INVALID')
   t=utc(req['now']);s=req['signal'];q=req['quote'];a=req['account']
   if s.get('complete') is not True or s.get('data_verified') is not True or s.get('clock')!=('MT5_UTC_CANDIDATE' if historical else 'SYNTHETIC_UTC'):return deny('CANDLE_UNVERIFIED')
   if historical and s.get('clock_certified') is not False:return deny('CANDLE_UNVERIFIED')
   open_t=utc(s['confirmation_start']);close_t=utc(s['confirmation_close']);decision=utc(s['decision_time'])
   if open_t.minute%15 or open_t.second or open_t.microsecond or close_t-open_t!=timedelta(minutes=15) or not open_t<close_t<=decision<=t:return deny('CANDLE_OR_SIGNAL_TIME_INVALID')
   if t-close_t>=timedelta(seconds=POLICY['signal_ttl_seconds']):return deny('SIGNAL_EXPIRED')
   grade=s['grade'];direction=s['direction'];sc=ratio(s['score'],ROUND_FLOOR)
   if direction not in ('LONG','SHORT') or grade not in ('A','B') or not (D(60)<=sc<=100) or (grade=='A')!=(sc>=80):return deny('GRADE_NOT_TRADEABLE')
   ok,active=session(t)
   if not ok:return deny('SESSION_BLOCK')
   if historical and req['profile']=='RESEARCH_STRICT_10':return deny('NEWS_UNKNOWN')
   ncode,ok=news(t,req['profile'],req['news'])
   if not ok:return deny(ncode)
   qt=utc(q['time'])
   if qt>t:return deny('QUOTE_FUTURE')
   if t-qt>timedelta(seconds=POLICY['quote_max_seconds']):return deny('QUOTE_STALE')
   bid,ask=dec(q['bid']),dec(q['ask'])
   if not 0<bid<ask:return deny('QUOTE_INVALID_SPREAD')
   if (ask-bid)/D('.0001')>dec(POLICY['spread_max_pips']):return deny('SPREAD_TOO_WIDE')
   if historical:
    if q.get('tradeable') is not None or q.get('tradeability')!='ASSUMED_POSITIVE_SPREAD_RESEARCH':return deny('TRADEABILITY_UNKNOWN')
   elif q.get('tradeable') is not True:return deny('TRADEABILITY_UNKNOWN')
   at=utc(a['time']);start=utc(a['read_started_at'])
   if not start<=at<=t:return deny('ACCOUNT_TIME_INVALID')
   if t-start>timedelta(seconds=POLICY['account_max_seconds']):return deny('ACCOUNT_STALE')
   if a.get('verified') is not True or a.get('unresolved_accounted') is not True or a.get('generation_consistent') is not True or a['transaction_id']!=a.get('reconciled_cursor') or a.get('account_id')!='SYNTHETIC':return deny('ACCOUNT_UNRECONCILED')
   funds=AccountFunds(a['account_id'],a['currency'],a['balance'],a['nav'],a['margin_available'],a['margin_used'],a['open_count'],a['pending_count'],a['transaction_id'])
   capital=min(funds.balance,funds.nav)
   from risk.trade_plan import ExposureReservation
   existing=[];money=[]
   for e in req['reservations']:
    if e.get('currency')!=funds.currency:return deny('RESERVATION_CURRENCY_MISMATCH')
    amount=dec(e['risk_home']);pct=dec(e['risk_pct']);basis=dec(e['capital_at_reservation'])
    if amount<=0 or basis<=0 or pct<=0 or amount!=basis*pct/100:return deny('RESERVATION_BASIS_INVALID')
    effective=max(pct,amount/capital*100) # no reduction of prior reservation by equity growth
    existing.append(ExposureReservation(e['id'],e['instrument'],e['direction'],e['grade'],effective,e['status'],e.get('margin_home')))
    money.append(dict(effective_pct=str(effective),**e))
   exposure=ExposureBook(a['account_id'],tuple(existing),True,True)
   losses=LossState(a['peak_nav'],a['loss_streak'],True,day_start_nav=a['day_start_nav'],daily_realized_loss_home=a['daily_loss_home'])
   inst=InstrumentRules(**req['rules'])
   if inst.instrument!=req['instrument'] or inst.kind!='CURRENCY' or inst.pip_location!=-4:return deny('INSTRUMENT_RULES_INVALID')
   c=req['costs']
   if c.get('verified_for_scenario') is not True or c.get('includes_financing_and_partial_costs') is not True:return deny('COST_BOUNDS_UNKNOWN')
   keys=['entry_bound_pips','exit_slippage_pips','fixed_cost_home','variable_cost_per_unit_home','loss_conversion_upper','margin_conversion_upper']
   v={k:dec(c[k]) for k in keys}
   if any(x<0 for x in v.values()) or min(v['loss_conversion_upper'],v['margin_conversion_upper'])<=0:return deny('COST_BOUNDS_INVALID')
   if v['loss_conversion_upper']<dec(q['loss_conversion']) or v['margin_conversion_upper']<dec(q['margin_conversion']):return deny('CONVERSION_BOUND_INVALID')
   quote=QuoteConversions(req['instrument'],bid,ask,qt,v['loss_conversion_upper'],v['margin_conversion_upper'])
   signal=SimpleNamespace(instrument=req['instrument'],direction=direction,grade=grade,score=sc,timestamp=decision,setup_id=s['setup_id'])
   atr=ratio(s['atr_confirmation']);lo=ratio(s['zone_low'],ROUND_FLOOR);hi=ratio(s['zone_high'],ROUND_CEILING)
   if not 0<lo<hi or atr<=0:return deny('STRUCTURE_INVALID')
   boundary=lo if direction=='LONG' else hi
   try:plan=TradePlanner().plan(signal,atr,funds,inst,quote,exposure,losses,now=t,structure_level=boundary)
   except PlanRejected as ex:
    msg=str(ex)
    codes={'Daily realized-loss entry lock':'DAILY_LOSS_LIMIT','Drawdown entry lock':'DRAWDOWN_LIMIT','Loss-streak entry lock':'LOSS_STREAK_LIMIT','Total reserved risk cap':'TOTAL_RISK_LIMIT',"Units smaller than broker's minimum tradable size":'UNITS_BELOW_MINIMUM'}
    return deny(codes.get(msg,'PLANNER_REJECTED'),planner_reason=msg)
   # Use the original observed bid/ask, then bound worse fill separately.
   # Quantize adverse prices OUTWARD; do not treat a bound as an observed quote.
   pip=inst.pip_size;step=inst.price_step;long=direction=='LONG'
   bound=(plan.entry+(1 if long else -1)*v['entry_bound_pips']*pip).quantize(step,rounding=ROUND_CEILING if long else ROUND_FLOOR)
   worst_exit=(plan.stop_loss+(-1 if long else 1)*v['exit_slippage_pips']*pip).quantize(step,rounding=ROUND_FLOOR if long else ROUND_CEILING)
   if min(bound,worst_exit)<=0:return deny('BOUND_PRICE_INVALID')
   dist=abs(bound-worst_exit);unit_risk=dist*v['loss_conversion_upper']+v['variable_cost_per_unit_home'];fixed=v['fixed_cost_home'];budget=plan.risk_budget_home
   if budget<=fixed or unit_risk<=0:return deny('COST_BUDGET_EXHAUSTED')
   per_unit_margin=inst.margin_rate*v['margin_conversion_upper']
   unsettled=sum((r.reserved_margin_home for r in exposure.reservations if r.status in ('PENDING','OUTCOME_UNKNOWN')),D(0))
   margin_cap=(funds.margin_available-unsettled)*RiskPolicy().max_margin_fraction
   caps=[abs(plan.units),(budget-fixed)/unit_risk,margin_cap/per_unit_margin]
   units=min(caps).quantize(inst.unit_step,rounding=ROUND_DOWN)
   if units<inst.minimum_trade_size or units<=0:return deny('UNITS_BELOW_MINIMUM')
   modeled_loss=units*unit_risk+fixed;margin=units*per_unit_margin
   if modeled_loss>budget or margin>margin_cap:return deny('POST_ROUND_CAP')
   # Worst entry bound -> gross 3R on stop distance; net reward after costs is a later measurement.
   target=(bound+(1 if long else -1)*3*abs(bound-plan.stop_loss)).quantize(step,rounding=ROUND_CEILING if long else ROUND_FLOOR)
   if target<=0:return deny('TARGET_INVALID')
   return dict(base,status='PREVIEW',first_reason='NONE',news_status=ncode,session=active,plan={
    'setup_id':s['setup_id'],'currency':funds.currency,'capital':str(capital),'risk_grade_pct':str(plan.reserved_risk_pct),'reserved_risk_home':str(budget),'modeled_loss_home':str(modeled_loss),'unit_risk_home':str(unit_risk),'estimated_margin_home':str(margin),'margin_cap_home':str(margin_cap),'units':str(units if long else -units),'observed_entry':str(plan.entry),'worst_entry':str(bound),'stop':str(plan.stop_loss),'worst_stop_fill':str(worst_exit),'target_gross':str(target),'structural_boundary':str(boundary),'atr_confirmation':str(atr),'fixed_cost_home':str(fixed),'reservation_basis':money,'stop_basis':plan.stop_basis})
 except (ValueError,KeyError,TypeError,ArithmeticError,PlanRejected) as ex:return deny('INPUT_INVALID',detail=type(ex).__name__)
def replay_adapter(req):return evaluate(json.loads(canonical(req)))
def observation_adapter(req):return evaluate(json.loads(canonical(req)))
