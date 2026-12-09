import unittest
from dataclasses import replace
from model import *
T=datetime(2024,1,3,12,tzinfo=timezone.utc)
def t(sec):return iso(T+timedelta(seconds=sec))
def c(id='A',decision=0,expiry=1800,direction='LONG',**kw):
 r=dict(id=id,decision=t(decision),expires=t(expiry),direction=direction,units='1000',stop='1.0990' if direction=='LONG' else '1.1020',target='1.1040' if direction=='LONG' else '1.0970',bound='1.1010' if direction=='LONG' else '1.0990',budget='20',gate='RESEARCH_PREVIEW')
 r.update(kw);return r
def q(sec,bid='1.1000',ask='1.1001',ordinal=0,**kw):
 r=dict(time=t(sec),ordinal=ordinal,bid=bid,ask=ask,quality='RESEARCH_VALID',entry_gate='RESEARCH_CLEAR');r.update(kw);return r
def z(cs,qs,**kw):return replay(cs,qs,**kw)
def stat(r,i='A'):return r['results'][i]['status']
class Test(unittest.TestCase):
 def test_causal_latency(self):
  r=z([c()],[q(0),q(.999),q(1),q(2,'1.1040','1.1041')]);self.assertEqual(stat(r),'RESOLVED_MODELED');self.assertEqual([x['time'] for x in r['events'] if x['event']=='ENTRY_MODELED'],[t(1)])
 def test_expired_keeps_late_quote(self):
  r=z([c(expiry=3),c('B',decision=5,expiry=40)],[q(6),q(7,'1.1040','1.1041')]);self.assertEqual(stat(r),'NO_ENTRY_EXPIRED');self.assertEqual(stat(r,'B'),'RESOLVED_MODELED')
 def test_stale_keeps_late_quote(self):
  r=z([c(),c('B',decision=30,expiry=80)],[q(31),q(32,'1.1040','1.1041')]);self.assertEqual(stat(r),'NO_ENTRY_STALE_QUOTE');self.assertEqual(stat(r,'B'),'RESOLVED_MODELED')
 def test_expiry_equality(self):
  r=z([c(expiry=1),c('B',decision=1,expiry=20)],[q(1),q(2),q(3,'1.1040','1.1041')]);self.assertEqual(stat(r),'NO_ENTRY_EXPIRED');self.assertEqual(stat(r,'B'),'RESOLVED_MODELED')
 def test_gap_limit_equality(self):
  r=z([c()],[q(21),q(22,'1.1040','1.1041')]);self.assertEqual(stat(r),'RESOLVED_MODELED')
 def test_ordinal_ties(self):
  r=z([c()],[q(1,ordinal=0),q(1,'1.1040','1.1041',ordinal=1)]);self.assertEqual(stat(r),'RESOLVED_MODELED');self.assertEqual(r['results']['A']['ordinal'],1)
 def test_duplicate_ordinal(self):
  with self.assertRaises(ValueError):z([c()],[q(1),q(1)])
 def test_out_of_order_quotes(self):
  with self.assertRaises(ValueError):z([c()],[q(2),q(1)])
 def test_no_reentry_same_instant(self):
  r=z([c(),c('B',decision=2)],[q(1),q(2,'1.1040','1.1041')]);self.assertEqual(stat(r,'B'),'NO_ENTRY_POSITION_OR_PENDING')
 def test_no_pending_queue(self):
  r=z([c(),c('B',decision=.5)],[q(1),q(2,'1.1040','1.1041')]);self.assertEqual(stat(r,'B'),'NO_ENTRY_POSITION_OR_PENDING')
 def test_price_bound(self):
  r=z([c()],[q(1,'1.10099','1.1010')]);self.assertEqual(stat(r),'NO_ENTRY_PRICE_BOUND')
 def test_short_price_bound(self):
  r=z([c(direction='SHORT')],[q(1,'1.0990','1.0991')]);self.assertEqual(stat(r),'NO_ENTRY_PRICE_BOUND')
 def test_spread(self):
  r=z([c()],[q(1,'1.1000','1.10026')]);self.assertEqual(stat(r),'NO_ENTRY_SPREAD')
 def test_bad_quote_flat(self):
  r=z([c()],[q(1,'1.1','1.1')]);self.assertEqual(stat(r),'NO_ENTRY_UNUSABLE_QUOTE')
 def test_malformed_price_open(self):
  r=z([c()],[q(1),q(2,'NaN','1.1')]);self.assertEqual(r['halt']['reason'],'UNUSABLE_QUOTE');self.assertEqual(r['last_verified_mark']['time'],t(1))
 def test_bad_quote_open(self):
  r=z([c()],[q(1),q(2,'1.1','1.1')]);self.assertEqual(r['halt']['reason'],'UNUSABLE_QUOTE');self.assertEqual(r['last_verified_mark']['time'],t(1))
 def test_stop_gap_fill(self):
  r=z([c()],[q(1),q(2,'1.0985','1.0986')]);self.assertEqual(r['results']['A']['exit_price'],'1.09840')
 def test_short_stop_gap_fill(self):
  r=z([c(direction='SHORT')],[q(1),q(2,'1.1024','1.1025')]);self.assertEqual(r['results']['A']['exit_price'],'1.10260')
 def test_limit_no_improvement(self):
  r=z([c()],[q(1),q(2,'1.1050','1.1051')]);self.assertEqual(r['results']['A']['exit_price'],'1.1040')
 def test_short_limit(self):
  r=z([c(direction='SHORT')],[q(1),q(2,'1.0968','1.0969')]);self.assertEqual(r['results']['A']['exit_price'],'1.0970')
 def test_cost_once(self):
  r=z([c()],[q(1),q(2,'1.1040','1.1041')]);x=r['results']['A'];self.assertEqual(D(x['net']),D(x['gross'])-D(x['fees'])-D(x['financing']));self.assertEqual(D(r['known_balance']),D(10000)+D(x['net']))
 def test_rollover_order(self):
  r=z([c()],[q(1),q(2,'1.1040','1.1041')],rollovers=[t(2)]);self.assertEqual(D(r['results']['A']['financing']),1);e=[x['event'] for x in r['events'] if x['time']==t(2)];self.assertLess(e.index('FINANCING_DEBIT'),e.index('RESOLVED_MODELED'))
 def test_rollover_entry_time(self):
  r=z([c()],[q(1),q(2,'1.1040','1.1041')],rollovers=[t(1)]);self.assertEqual(D(r['results']['A']['financing']),0)
 def test_financing_horizon(self):
  r=z([c()],[q(1),q(4)],rollovers=[t(2),t(3),t(4)]);self.assertEqual(r['halt']['reason'],'FINANCING_HORIZON_EXCEEDED')
 def test_finance_on_gap(self):
  r=z([c()],[q(1),q(32)],rollovers=[t(30)]);self.assertEqual(r['halt']['reason'],'QUOTE_GAP_BEFORE_ROLLOVER')
 def test_gate_at_execution(self):
  r=z([c()],[q(1,entry_gate='UNKNOWN')]);self.assertEqual(stat(r),'NO_ENTRY_GATE_AT_FILL')
 def test_risk_budget(self):
  r=z([c(budget='1')],[q(1)]);self.assertEqual(stat(r),'NO_ENTRY_RISK_BUDGET')
 def test_gap_halt_and_tail(self):
  r=z([c(),c('B',decision=40,expiry=70)],[q(1),q(3),q(31,'1.1040','1.1041'),q(41)]);self.assertEqual(r['halt']['reason'],'QUOTE_GAP');self.assertEqual(r['last_verified_mark']['time'],t(3));self.assertEqual(stat(r,'B'),'EXCLUDED_AFTER_HALT');self.assertIsNotNone(r['remaining_position'])
 def test_explicit_gap(self):
  r=z([c()],[q(1),q(3)],gaps=[t(2)]);self.assertEqual(r['halt']['reason'],'SOURCE_GAP')
 def test_pending_gap(self):
  r=z([c()],[q(1)],gaps=[t(.5)]);self.assertEqual(stat(r),'UNRESOLVED_PENDING')
 def test_margin_halt_pre_exit(self):
  r=z([c(units='1000',budget='100')],[q(1),q(2,'1.0000','1.0001')],initial_balance='30');self.assertEqual(r['halt']['reason'],'MARGIN_DEFICIT');self.assertEqual(r['last_verified_mark']['time'],t(1));self.assertEqual(stat(r),'UNRESOLVED_POSITION')
 def test_unresolved_end(self):
  r=z([c()],[q(1)]);self.assertEqual(r['halt']['reason'],'END_WITH_OPEN_POSITION')
 def test_end_no_quote(self):
  r=z([c()],[]);self.assertEqual(stat(r),'NO_ENTRY_NO_QUOTE')
 def test_deterministic(self):
  a=z([c()],[q(1),q(2,'1.1040','1.1041')]);b=z([c()],[q(1),q(2,'1.1040','1.1041')]);self.assertEqual(a,b);self.assertFalse(a['entry_allowed'])
 def test_short_margin_and_commission(self):
  r=z([c(direction='SHORT')],[q(1),q(2,'1.0968','1.0969')],policy=replace(Policy(),variable_cost_per_unit_side='.001'));self.assertEqual(stat(r),'RESOLVED_MODELED');self.assertEqual(D(r['results']['A']['fees']),4)
if __name__=='__main__':unittest.main(verbosity=2)
