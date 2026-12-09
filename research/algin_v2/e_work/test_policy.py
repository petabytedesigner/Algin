import unittest,copy,sys,os,csv
from policy import *
T=utc('2026-12-08T10:00:00Z')
def stamp(t):return t.isoformat()
def fixture(direction='LONG',grade='B'):
 return {'mode':'SYNTHETIC_RESEARCH','instrument':'EUR_USD','profile':'RESEARCH_OFF','now':stamp(T),
 'signal':{'complete':True,'data_verified':True,'clock':'SYNTHETIC_UTC','setup_id':'algin-setup-'+'1'*40,'direction':direction,'grade':grade,'score':'80' if grade=='A' else '74','confirmation_start':stamp(T-timedelta(minutes=15)),'confirmation_close':stamp(T),'decision_time':stamp(T),'atr_confirmation':'1/1000','zone_low':'1.0998','zone_high':'1.1002'},
 'news':{},
 'quote':{'time':stamp(T),'bid':'1.1004' if direction=='LONG' else '1.0995','ask':'1.1005' if direction=='LONG' else '1.0996','tradeable':True,'loss_conversion':'1','margin_conversion':'1.1005'},
 'account':{'account_id':'SYNTHETIC','time':stamp(T),'read_started_at':stamp(T-timedelta(seconds=2)),'verified':True,'unresolved_accounted':True,'generation_consistent':True,'transaction_id':'20','reconciled_cursor':'20','currency':'USD','balance':'10000','nav':'9900','margin_available':'9000','margin_used':'0','open_count':0,'pending_count':0,'peak_nav':'10000','day_start_nav':'10000','daily_loss_home':'0','loss_streak':0},
 'reservations':[],'rules':{'instrument':'EUR_USD','kind':'CURRENCY','pip_location':-4,'display_precision':5,'units_precision':0,'minimum_trade_size':'1','maximum_order_units':'1000000','maximum_position_size':'0','margin_rate':'.02'},
 'costs':{'verified_for_scenario':True,'includes_financing_and_partial_costs':True,'entry_bound_pips':'2','exit_slippage_pips':'1','fixed_cost_home':'3','variable_cost_per_unit_home':'.00002','loss_conversion_upper':'1','margin_conversion_upper':'1.101'}}
def setage(r,minutes):
 for k,off in [('confirmation_start',15),('confirmation_close',0),('decision_time',0)]:r['signal'][k]=stamp(T-timedelta(minutes=minutes+off))
def strict_news():
 return {'verified':True,'point_in_time':True,'known_at':stamp(T-timedelta(minutes=20)),'unresolved':False,'currencies':['EUR','USD'],'coverage_start':stamp(T-timedelta(hours=1)),'coverage_end':stamp(T+timedelta(hours=1)),'windows':[]}
class Test(unittest.TestCase):
 def do(self,r,code):
  x=replay_adapter(r);self.assertEqual(x,observation_adapter(r));self.assertEqual(x['first_reason'],code);self.assertFalse(x['entry_allowed']);return x
 def test_long_short(self):
  for d in ['LONG','SHORT']:
   x=self.do(fixture(d),'NONE')['plan'];self.assertLessEqual(D(x['modeled_loss_home']),D(x['reserved_risk_home']));self.assertLessEqual(D(x['estimated_margin_home']),D(x['margin_cap_home']));self.assertEqual(D(x['units'])>0,d=='LONG');self.assertEqual(x['stop_basis'],'ATR+STRUCTURE')
 def test_old_signal_fresh_quote(self):
  r=fixture();setage(r,30);self.do(r,'SIGNAL_EXPIRED')
 def test_just_before_signal_expiry(self):
  r=fixture();setage(r,15);r['now']=stamp(T+timedelta(minutes=14,seconds=59));r['quote']['time']=r['now'];r['account']['time']=r['now'];r['account']['read_started_at']=r['now'];self.do(r,'NONE')
 def test_late_scan_cannot_renew_signal(self):
  r=fixture();setage(r,30);r['signal']['decision_time']=stamp(T);self.do(r,'SIGNAL_EXPIRED')
 def test_future_quote(self):
  r=fixture();r['quote']['time']=stamp(T+timedelta(seconds=1));self.do(r,'QUOTE_FUTURE')
 def test_quote_stale(self):
  r=fixture();r['quote']['time']=stamp(T-timedelta(seconds=21));self.do(r,'QUOTE_STALE')
 def test_quote_exact_age(self):
  r=fixture();r['quote']['time']=stamp(T-timedelta(seconds=20));self.do(r,'NONE')
 def test_account_stale(self):
  r=fixture();r['account']['read_started_at']=stamp(T-timedelta(seconds=21));self.do(r,'ACCOUNT_STALE')
 def test_account_exact_age(self):
  r=fixture();r['account']['read_started_at']=stamp(T-timedelta(seconds=20));self.do(r,'NONE')
 def test_account_mismatch(self):
  r=fixture();r['account']['reconciled_cursor']='19';self.do(r,'ACCOUNT_UNRECONCILED')
 def test_unknown_tradeability(self):
  r=fixture();r['quote']['tradeable']=None;self.do(r,'TRADEABILITY_UNKNOWN')
 def test_zero_spread(self):
  r=fixture();r['quote']['ask']=r['quote']['bid'];self.do(r,'QUOTE_INVALID_SPREAD')
 def test_spread_cap(self):
  r=fixture();r['quote']['ask']='1.10065';self.do(r,'NONE');r['quote']['ask']='1.10066';self.do(r,'SPREAD_TOO_WIDE')
 def test_news_strict_unknown(self):
  r=fixture();r['profile']='RESEARCH_STRICT_10';self.do(r,'NEWS_UNKNOWN')
 def test_news_window_half_open(self):
  r=fixture();r['profile']='RESEARCH_STRICT_10';n=strict_news();r['news']=n
  n['windows']=[(stamp(T),stamp(T+timedelta(minutes=20)))];self.do(r,'NEWS_WINDOW')
  n['windows']=[(stamp(T-timedelta(minutes=20)),stamp(T))];self.do(r,'NONE')
 def test_mask_not_clearance(self):
  r=fixture();r['profile']='RESEARCH_MASK_10';self.do(r,'NEWS_MASK_NO_CLEARANCE')
 def test_coverage_missing_currency(self):
  r=fixture();r['profile']='RESEARCH_STRICT_10';r['news']=strict_news();r['news']['currencies']=['USD'];self.do(r,'NEWS_UNKNOWN')
 def test_future_revision(self):
  r=fixture();r['profile']='RESEARCH_STRICT_10';r['news']=strict_news();r['news']['known_at']=stamp(T+timedelta(seconds=1));self.do(r,'NEWS_UNKNOWN')
 def test_first_reason(self):
  r=fixture();setage(r,30);r['quote']['time']=stamp(T-timedelta(seconds=100));r['account']['verified']=False;self.do(r,'SIGNAL_EXPIRED')
 def test_candle_future(self):
  r=fixture();r['signal']['confirmation_close']=stamp(T+timedelta(minutes=15));self.do(r,'CANDLE_OR_SIGNAL_TIME_INVALID')
 def test_grade(self):
  r=fixture();r['signal']['score']='59.999';self.do(r,'GRADE_NOT_TRADEABLE')
 def test_grade_mismatch(self):
  r=fixture();r['signal']['score']='80';self.do(r,'GRADE_NOT_TRADEABLE')
 def test_costs_unknown(self):
  r=fixture();r['costs']['verified_for_scenario']=False;self.do(r,'COST_BOUNDS_UNKNOWN')
 def test_cost_budget(self):
  r=fixture();r['costs']['fixed_cost_home']='50';self.do(r,'COST_BUDGET_EXHAUSTED')
 def test_min_units(self):
  r=fixture();r['rules']['minimum_trade_size']='100000';self.do(r,'UNITS_BELOW_MINIMUM')
 def test_risk_cap_existing(self):
  r=fixture('LONG','A');r['reservations']=[{'id':'old','instrument':'GBP_USD','direction':'LONG','grade':'B','currency':'USD','risk_home':'50','risk_pct':'.5','capital_at_reservation':'10000','status':'OUTCOME_UNKNOWN','margin_home':'100'}];self.do(r,'TOTAL_RISK_LIMIT')
 def test_capital_basis(self):
  r=fixture();x=self.do(r,'NONE')['plan'];self.assertEqual(D(x['capital']),9900);self.assertEqual(D(x['reserved_risk_home']),D('49.5'))
 def test_equity_drop_existing(self):
  r=fixture();r['reservations']=[{'id':'old','instrument':'GBP_USD','direction':'LONG','grade':'B','currency':'USD','risk_home':'50','risk_pct':'.5','capital_at_reservation':'10000','status':'OUTCOME_UNKNOWN','margin_home':'100'}];self.do(r,'TOTAL_RISK_LIMIT')
 def test_bad_basis(self):
  r=fixture();r['reservations']=[{'id':'old','instrument':'GBP_USD','direction':'LONG','grade':'B','currency':'USD','risk_home':'1','risk_pct':'.5','capital_at_reservation':'10000','status':'OUTCOME_UNKNOWN','margin_home':'100'}];self.do(r,'RESERVATION_BASIS_INVALID')
 def test_margin_cap(self):
  r=fixture();r['account']['margin_available']='100';x=self.do(r,'NONE')['plan'];self.assertLessEqual(D(x['estimated_margin_home']),50)
 def test_daily_loss(self):
  r=fixture();r['account']['daily_loss_home']='200';self.do(r,'DAILY_LOSS_LIMIT')
 def test_drawdown(self):
  r=fixture();r['account']['nav']='9500';self.do(r,'DRAWDOWN_LIMIT')
 def test_streak(self):
  r=fixture();r['account']['loss_streak']=3;self.do(r,'LOSS_STREAK_LIMIT')
 def test_conversion_bound(self):
  r=fixture();r['costs']['loss_conversion_upper']='.9';self.do(r,'CONVERSION_BOUND_INVALID')
 def test_protection_not_entry(self):
  # Entry engine never authorizes any orders or claims position-management status.
  r=fixture();r['profile']='RESEARCH_STRICT_10';x=self.do(r,'NEWS_UNKNOWN');self.assertNotIn('management_denied',x)
 def test_sessions_dst(self):
  for d,lab in [('2024-03-11T12:00:00Z','London'),('2024-03-11T16:59:59Z','London'),('2024-03-11T17:00:00Z','New York'),('2024-04-01T07:00:00Z','London'),('2024-04-01T16:00:00Z','New York')]:self.assertEqual(session(d),(True,lab))
 def test_week_fx(self):
  self.assertEqual(session('2024-03-15T20:59:59Z',False)[0],True);self.assertEqual(session('2024-03-15T21:00:00Z',False)[0],False);self.assertEqual(session('2024-03-17T20:59:59Z',False)[0],False);self.assertEqual(session('2024-03-17T21:00:00Z',False)[0],True)
 def test_deterministic_reconstruction(self):
  x=self.do(fixture(),'NONE');self.assertEqual(x,evaluate(x['request']));self.assertEqual(x['request_sha'],sha(x['request']))
 def test_cost_scope_unknown(self):
  r=fixture();r['costs']['includes_financing_and_partial_costs']=False;self.do(r,'COST_BOUNDS_UNKNOWN')
 def test_reservation_currency(self):
  r=fixture();r['reservations']=[{'id':'old','instrument':'GBP_USD','direction':'LONG','grade':'B','currency':'EUR','risk_home':'50','risk_pct':'.5','capital_at_reservation':'10000','status':'OUTCOME_UNKNOWN','margin_home':'100'}];self.do(r,'RESERVATION_CURRENCY_MISMATCH')
 def test_operation_blocked(self):
  r=fixture();r['profile']='OPERATIVE_OFF_30';self.do(r,'CONTEXT_INVALID')
if __name__=='__main__':unittest.main(verbosity=2)
