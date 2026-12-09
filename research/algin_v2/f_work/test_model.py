import unittest,tempfile,os,sys,subprocess,json
from decimal import Decimal as D
from pathlib import Path
from model import Journal,encode,digest
T='2026-12-08T23:59:50+00:00';DAY='2026-12-09T00:00:00+00:00';AFTER='2026-12-09T00:00:01+00:00'
A=dict(attempt='a1',intent='i1',request_hash='a'*64)
def event(i,k,time=T,**kw):return dict(id=str(i),kind=k,time=time,**kw)
def trans(i,k,time=T,**kw):return event(i,k,time,tx='tx'+str(i),evidence='SYNTHETIC_TRANSACTION',**kw)
class F(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.path=self.tmp.name+'/events.db';self.j=Journal(self.path);self.add(1,'START',balance='10000')
 def tearDown(self):self.j.close();self.tmp.cleanup()
 def add(self,i,k,time=T,**kw):return self.j.append(event(i,k,time,**kw))
 def tx(self,i,k,time=T,**kw):return self.j.append(trans(i,k,time,**kw))
 def reserve(self):
  self.add(2,'OBSERVE',candle='c1');return self.add(3,'RESERVE',candle='c1',risk='50',margin='23',units='1000',direction='LONG',**A)
 def flight(self):
  self.reserve();return self.add(4,'IN_FLIGHT',**A)
 def open(self):
  self.flight();return self.tx(5,'OPEN',trade='p1',units='1000',price='1.1000',fee='1',margin_rate='.02',**A)
 def mark(self,i=6,time=T,bid='1.1010',ask='1.1012',ordinal=0):return self.add(i,'MARK',time,bid=bid,ask=ask,ordinal=ordinal)
 def reduce(self,i=7,time=T,units='400',price='1.102',gross='.8',fee='.5',**extra):
  return self.tx(i,'REDUCE',time,trade='p1',units=units,price=price,gross=gross,fee=fee,**{**A,**extra})
 def restart(self):self.j.close();self.j=Journal(self.path);return self.j.snapshot()
 def test_01_observation(self):self.add(2,'OBSERVE',candle='c1');s=self.restart();self.assertEqual(s['candles']['c1']['status'],'OBSERVED');self.assertEqual(s['reserved_risk'],0)
 def test_02_decided_no_order(self):self.add(2,'OBSERVE',candle='c1');self.add(3,'DECIDE_NO_ORDER',candle='c1',reason='NO_SIGNAL');self.assertEqual(self.restart()['candles']['c1']['status'],'DECIDED_NO_ORDER')
 def test_03_reserved_restart(self):self.reserve();s=self.restart();self.assertEqual(s['candles']['c1']['status'],'RESERVED');self.assertEqual(s['reserved_risk'],50);self.assertTrue(s['blocked'])
 def test_04_atomic_rollback(self):
  self.add(2,'OBSERVE',candle='c1')
  with self.assertRaises(RuntimeError):self.j.append(event(3,'RESERVE',candle='c1',risk='50',margin='23',units='1000',direction='LONG',**A),fail_before_commit=True)
  self.assertEqual(self.restart()['reserved_risk'],0);self.assertEqual(self.j.snapshot()['candles']['c1']['status'],'OBSERVED')
 def test_05_hard_crash_before_commit(self):
  self.add(2,'OBSERVE',candle='c1');self.j.close()
  code="import os,sys;from model import Journal;import json;j=Journal(sys.argv[1]);j.append(json.loads(sys.argv[2]),before_commit=lambda: os._exit(91))"
  e=event(3,'RESERVE',candle='c1',risk='50',margin='23',units='1000',direction='LONG',**A)
  r=subprocess.run([sys.executable,'-c',code,self.path,encode(e)],cwd=Path(__file__).parent)
  self.j=Journal(self.path);self.assertEqual(r.returncode,91);self.assertEqual(self.j.snapshot()['reserved_risk'],0)
 def test_06_hard_crash_after_commit(self):
  self.reserve();self.j.close()
  code="import os,sys;from model import Journal;import json;j=Journal(sys.argv[1]);j.append(json.loads(sys.argv[2]));os._exit(92)"
  r=subprocess.run([sys.executable,'-c',code,self.path,encode(event(4,'IN_FLIGHT',**A))],cwd=Path(__file__).parent)
  self.j=Journal(self.path);self.assertEqual(r.returncode,92);self.assertEqual(self.j.recover()[0]['action'],'RECONCILE_ONLY_NO_RESEND');self.assertEqual(self.j.snapshot()['reserved_risk'],50)
 def test_07_timeout(self):self.flight();self.add(5,'UNKNOWN',**A);s=self.restart();self.assertEqual(s['attempts']['a1']['status'],'UNKNOWN');self.assertIsNone(s['nav']);self.assertEqual(s['reserved_margin'],23)
 def test_08_block_double_reservation(self):
  self.flight();self.add(5,'UNKNOWN',**A);self.add(6,'OBSERVE',candle='c2')
  with self.assertRaises(ValueError):self.add(7,'RESERVE',candle='c2',risk='1',margin='2',units='1',direction='LONG',attempt='a2',intent='i2',request_hash='b'*64)
 def test_09_wrong_identity(self):
  self.flight()
  with self.assertRaises(ValueError):self.add(5,'UNKNOWN',**{**A,'intent':'wrong'})
 def test_10_missing_proof(self):
  self.flight()
  with self.assertRaises(ValueError):self.add(5,'REJECTED',**A)
 def test_11_proven_reject(self):self.flight();self.add(5,'UNKNOWN',**A);s=self.tx(6,'REJECTED',**A);self.assertEqual(s['reserved_risk'],0);self.assertEqual(s['balance'],10000)
 def test_12_proven_fill(self):s=self.open();self.assertEqual(s['balance'],9999);self.assertEqual(s['reserved_margin'],0);self.assertEqual(s['reserved_risk'],50)
 def test_13_mark(self):self.open();s=self.mark();self.assertEqual(s['nav'],10000);self.assertEqual(s['margin_used'],D('22.024'))
 def test_14_partial(self):self.open();self.mark();s=self.reduce();self.assertEqual(s['trade']['units'],600);self.assertEqual(s['balance'],D('9999.3'));self.assertEqual(s['reserved_risk'],50)
 def test_15_final(self):self.open();self.mark();self.reduce();s=self.reduce(8,units='600',price='1.103',gross='1.8',fee='.5');self.assertEqual(s['balance'],D('10000.6'));self.assertEqual(s['closed'][0]['net'],D('.6'));self.assertEqual(s['reserved_risk'],0)
 def test_16_financing(self):self.open();self.mark();s=self.tx(7,'FINANCING',trade='p1',amount='-.7',**A);self.assertEqual(s['balance'],D('9998.3'));self.assertEqual(s['daily_loss'],D('1.7'))
 def test_17_idempotent(self):self.open();self.mark();s=self.reduce();self.assertEqual(self.reduce(),s)
 def test_18_duplicate_tx(self):
  self.open();self.mark();self.reduce();e=trans(8,'REDUCE',trade='p1',units='400',price='1.102',gross='.8',fee='.5',**A);e['tx']='tx7'
  with self.assertRaises(ValueError):self.j.append(e)
 def test_19_conflict_event(self):
  self.open();self.mark();self.reduce()
  with self.assertRaises(ValueError):self.reduce(price='1.101')
 def test_20_overreduce(self):
  self.open()
  with self.assertRaises(ValueError):self.reduce(units='1001',gross='2.002')
 def test_21_gross_mismatch(self):
  self.open()
  with self.assertRaises(ValueError):self.reduce(gross='99')
 def test_22_negative_fee(self):
  self.open()
  with self.assertRaises(ValueError):self.reduce(fee='-1')
 def test_23_day_open(self):self.open();self.mark();s=self.add(7,'DAY',DAY);self.assertEqual(s['day_start_nav'],10000);self.assertEqual(s['daily_loss'],0);self.assertEqual(s['trade']['units'],1000);self.assertEqual(s['reserved_risk'],50);self.assertEqual(s,self.restart())
 def test_24_day_unknown(self):self.flight();self.add(5,'UNKNOWN',**A);s=self.add(6,'DAY',DAY);self.assertIsNone(s['day_start_nav']);self.assertEqual(s['reserved_risk'],50)
 def test_25_day_stale(self):self.open();self.mark();self.add(7,'DAY',DAY);s=self.add(8,'DAY','2026-12-10T00:00:00+00:00');self.assertIsNone(s['day_start_nav']);self.assertIsNone(s['nav'])
 def test_26_day_missing(self):
  self.open()
  with self.assertRaises(ValueError):self.mark(time=AFTER)
 def test_27_boundary_not_backfilled(self):self.open();self.add(6,'DAY',DAY);s=self.mark(7,AFTER);self.assertIsNone(s['day_start_nav']);self.assertTrue(s['blocked'])
 def test_28_same_timestamp_ordinals(self):self.open();self.mark();self.assertEqual(self.mark(7,ordinal=1)['nav'],10000)
 def test_29_duplicate_ordinal(self):
  self.open();self.mark()
  with self.assertRaises(ValueError):self.mark(7)
 def test_30_halt_open(self):
  self.open();self.mark();s=self.add(7,'HALT',reason='GAP');self.assertIsNone(s['nav']);self.assertEqual(s['reserved_risk'],50)
  with self.assertRaises(ValueError):self.reduce(8)
 def test_31_halt_pending(self):self.reserve();s=self.add(4,'HALT',reason='GAP');self.assertEqual(s['attempts']['a1']['status'],'UNKNOWN');self.assertEqual(s['reserved_risk'],50)
 def test_32_funding(self):s=self.tx(2,'FUNDING',amount='100');self.assertEqual(s['balance'],10100);self.assertEqual(s['trade_net'],0);self.assertTrue(s['blocked'])
 def test_33_time_regression(self):
  with self.assertRaises(ValueError):self.add(2,'OBSERVE','2026-12-08T23:00:00+00:00',candle='c')
 def test_34_tamper(self):
  self.reserve();self.j.db.execute("UPDATE events SET hash='bad' WHERE seq=2")
  with self.assertRaises(ValueError):self.j.snapshot()
 def test_35_transaction_rollback(self):
  self.open();self.mark()
  with self.assertRaises(RuntimeError):self.j.append(trans(7,'REDUCE',trade='p1',units='400',price='1.102',gross='.8',fee='.5',**A),fail_before_commit=True)
  self.assertEqual(self.restart()['trade']['units'],1000);self.assertEqual(self.reduce()['trade']['units'],600)
 def test_36_loss_streak(self):self.open();s=self.reduce(units='1000',price='1.099',gross='-1',fee='1');self.assertEqual(s['loss_streak'],1);self.assertEqual(s['daily_loss'],3)
 def test_37_no_future_quote(self):self.open();self.assertIsNone(self.j.snapshot()['nav'])
 def test_38_missing_finance_amount(self):
  self.open()
  with self.assertRaises(KeyError):self.tx(7,'FINANCING',trade='p1',**A)
 def test_39_unknown_original_id_only(self):
  self.flight();self.add(5,'UNKNOWN',**A);s=self.tx(6,'OPEN',trade='p1',units='1000',price='1.1',fee='1',margin_rate='.02',**A);self.assertEqual(s['attempts']['a1']['status'],'FILLED')
 def test_40_reuse_candle(self):
  self.add(2,'OBSERVE',candle='c1')
  with self.assertRaises(ValueError):self.add(3,'OBSERVE',candle='c1')
 def test_41_deficit(self):
  self.open();self.mark();s=self.mark(7,bid='0.00001',ask='1000.00000',ordinal=1);self.assertEqual(s['halt'],'MARGIN_DEFICIT');self.assertIsNone(s['nav']);self.assertEqual(s['reserved_risk'],50)
 def test_42_partial_open_refused(self):
  self.flight()
  with self.assertRaises(ValueError):self.tx(5,'OPEN',trade='p1',units='500',price='1.1',fee='1',margin_rate='.02',**A)
  self.assertEqual(self.j.snapshot()['reserved_risk'],50);self.assertIsNone(self.j.snapshot()['nav'])
 def test_43_short(self):
  self.add(2,'OBSERVE',candle='c1');self.add(3,'RESERVE',candle='c1',risk='50',margin='23',units='1000',direction='SHORT',**A);self.add(4,'IN_FLIGHT',**A);self.tx(5,'OPEN',trade='p1',units='1000',price='1.100',fee='1',margin_rate='.02',**A)
  s=self.mark(bid='1.0988',ask='1.099');self.assertEqual(s['nav'],10000)
  s=self.reduce(units='1000',price='1.099',gross='1',fee='0');self.assertEqual(s['trade_net'],0)
 def test_44_posting_sum(self):
  self.open();self.mark();self.reduce();self.tx(8,'FINANCING',trade='p1',amount='-.7',**A);s=self.reduce(9,units='600',price='1.103',gross='1.8',fee='.5')
  self.assertEqual(s['balance'],10000+sum(p['delta'] for p in s['postings']));self.assertEqual(s['trade_net'],s['closed'][0]['net'])
 def test_45_bridge(self):
  from bridge import bridge
  result=bridge(Path(__file__).parent.parent/'ee_work/E_to_EE_trace.json');self.assertTrue(result['match'])
if __name__=='__main__':unittest.main(verbosity=2)
