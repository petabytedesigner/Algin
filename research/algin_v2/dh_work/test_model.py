import unittest,tempfile,os,json
from dataclasses import replace
from fractions import Fraction as F
from model import *
T=1704067200
def history():
 out=[bar(T+i*Q,'1.0994','1.0999','1.0989','1.0994') for i in range(50)]
 out[-4]=bar(T+46*Q,'1.0995','1.1000','1.0990','1.0995')
 out.append(bar(T+50*Q,'1.0994','1.1005','1.0994','1.1003'))
 return out
def mirror(b):
 p=F('2.2');v=[str(p-price(b[k])) for k in ('open','low','high','close')]
 return bar(ts(b['time']),*v)
def confirm(s,n=1,depth='1.10008'):
 return bar(ts(s.breakout_time)+n*Q,'1.10025','1.10050',depth,'1.10045')
def bad(s,n=1):
 return bar(ts(s.breakout_time)+n*Q,'1.10021','1.10085','1.10018','1.10031')
def neutral(s,n=1):
 return bar(ts(s.breakout_time)+n*Q,'1.1003','1.1005','1.10025','1.1004')
def gate(status='PASS',m='1'):
 return dict(status=status,metrics={k:m for k in ('trend_strength','candle_quality','ema_alignment','atr_normalized')},pattern_quality='1',atr_confirmation='.002',ema20='1.1001',ema50='1.0999',history_sha='a'*64)
class Test(unittest.TestCase):
 def setUp(self):
  self.h=history();self.s=discover(self.h,'EUR_USD','LONG','SYNTHETIC','b'*64);assert self.s
  self.tmp=tempfile.TemporaryDirectory();self.path=os.path.join(self.tmp.name,'test.sqlite');self.j=Journal(self.path);self.j.add('test',self.s)
 def tearDown(self):self.j.db.close();self.tmp.cleanup()
 def step(self,b,g=None):return self.j.step('test',self.s.setup_id,b,decision_at=ts(b['time'])+Q,gate=g)
 def candidate(self):return self.j.candidate('test',self.s.setup_id)
 def test_snapshot(self):
  self.assertEqual(F(self.s.atr_ref),F('.001'));self.assertEqual(F(self.s.low),F('1.0998'));self.assertEqual(F(self.s.high),F('1.1002'));self.assertNotEqual(self.s.atr_ref,self.s.atr_breakout)
  self.assertEqual(self.s.pivot_known_at,iso(ts(self.s.breakout_time)-Q))
 def test_sliding_id(self):
  x=discover(self.h[10:],'EUR_USD','LONG','SYNTHETIC','b'*64)
  self.assertEqual(x.setup_id,self.s.setup_id);self.assertEqual(x.low,self.s.low)
 def test_short_symmetry(self):
  s=discover(list(map(mirror,self.h)),'EUR_USD','SHORT','SYNTHETIC','b'*64);self.assertIsNotNone(s)
  self.assertEqual(scan_retest(s,mirror(confirm(self.s))),direct_retest(s,mirror(confirm(self.s))))
  self.assertTrue(retest(s,mirror(confirm(self.s)))[0])
 def test_depth_boundary(self):
  for d,ok in [('1.10020',True),('1.10008',True),('1.10007',False),('1.10000',False),('1.10021',False)]:
   b=confirm(self.s,depth=d);self.assertEqual(scan_retest(self.s,b),direct_retest(self.s,b));self.assertEqual(retest(self.s,b)[0],ok)
 def test_no_breakout_same_bar(self):self.assertEqual(self.step(self.h[-1]),'DUPLICATE_BREAKOUT')
 def test_bad_wick_not_consume(self):
  self.assertFalse(retest(self.s,bad(self.s))[0]);self.assertEqual(self.step(bad(self.s)),'WAIT_RETEST');self.assertEqual(self.step(confirm(self.s,2),gate()),'CONSUMED')
 def test_restart(self):
  self.step(bad(self.s));self.j.db.close();self.j=Journal(self.path);self.assertEqual(self.j.state('test',self.s.setup_id),('WAIT_RETEST',ts(self.s.breakout_time)+Q));self.assertEqual(self.step(confirm(self.s,2),gate()),'CONSUMED');self.assertIsNotNone(self.candidate())
 def test_repeat(self):
  b=confirm(self.s);self.step(b,gate());x=self.candidate();self.assertEqual(self.step(b,gate()),'DUPLICATE');self.assertEqual(self.step(confirm(self.s,2),gate()),'CONSUMED');self.assertEqual(self.candidate(),x)
 def test_conflict(self):
  b=confirm(self.s);self.step(b,gate());b['high']='1.10045';self.assertEqual(self.step(b,gate()),'BLOCKED_CONFLICT');self.assertIsNone(self.candidate())
 def test_gate_denial_consumes(self):
  for status in ('NEWS_UNKNOWN','TREND_OR_RESET','PATTERN_REJECTED','RISK_DENIED'):
   j=Journal(':memory:');j.add('x',self.s);b=confirm(self.s);self.assertEqual(j.step('x',self.s.setup_id,b,decision_at=ts(b['time'])+Q,gate=gate(status)),'CONSUMED');self.assertIsNone(j.candidate('x',self.s.setup_id));j.db.close()
 def test_grade_denial(self):
  self.step(confirm(self.s),gate(m='0'));self.assertIsNone(self.candidate());self.assertEqual(self.step(confirm(self.s,2),gate()),'CONSUMED')
 def test_unknown_gate(self):self.assertEqual(self.step(confirm(self.s)),'CONSUMED');self.assertIsNone(self.candidate())
 def test_fourth(self):
  for n in (1,2,3):self.assertEqual(self.step(neutral(self.s,n)),'WAIT_RETEST')
  self.assertEqual(self.step(confirm(self.s,4),gate()),'CONSUMED')
 def test_expiry(self):
  for n in (1,2,3):self.step(neutral(self.s,n))
  self.assertEqual(self.step(neutral(self.s,4)),'EXPIRED');self.assertEqual(self.step(confirm(self.s,5),gate()),'EXPIRED')
 def test_gap(self):self.assertEqual(self.step(confirm(self.s,2),gate()),'UNKNOWN');self.assertIsNone(self.candidate())
 def test_close_cross(self):
  self.assertEqual(self.step(bar(ts(self.s.breakout_time)+Q,'1.1001','1.1003','1.0996','1.0997')),'INVALIDATED')
 def test_equal_far_boundary(self):
  self.assertEqual(self.step(bar(ts(self.s.breakout_time)+Q,'1.1001','1.1003','1.0996','1.0998')),'WAIT_RETEST')
 def test_incomplete(self):
  b=confirm(self.s);b['complete']=False;self.assertEqual(self.step(b),'UNKNOWN')
 def test_not_closed(self):
  b=confirm(self.s);self.assertEqual(self.j.step('test',self.s.setup_id,b,decision_at=ts(b['time'])+Q-1,gate=gate()),'NOT_CLOSED');self.assertEqual(self.j.state('test',self.s.setup_id)[0],'WAIT_RETEST')
 def test_no_lookahead(self):
  self.assertIsNone(discover(self.h[:-1],'EUR_USD','LONG','SYNTHETIC','b'*64))
  # pivot newly produced by breakout cannot enter the pre-breakout list
  self.assertLessEqual(ts(self.s.pivot_known_at),ts(self.s.breakout_time))
 def test_gradual(self):
  a=self.h.copy();a[-2]=bar(ts(a[-2]['time']),'1.0995','1.10004','1.0994','1.10003')
  self.assertIsNone(discover(a,'EUR_USD','LONG','SYNTHETIC','b'*64))
 def test_evidence(self):
  self.step(confirm(self.s),gate());x=json.loads(json.dumps(self.candidate()));self.assertEqual(x['snapshot']['atr_ref'],'1/1000');self.assertEqual(x['atr_confirmation'],'1/500');self.assertEqual(x['structure_level'],self.s.low);self.assertFalse(x['authorization']);self.assertEqual(x['signal_timestamp'],x['confirmation_closed_at']);self.assertIn(x['grade'],('A','B'))
 def test_snapshot_conflict(self):
  with self.assertRaises(ValueError):self.j.add('test',replace(self.s,low='1.0'))
 def test_bad_ohlc(self):
  b=confirm(self.s);b['low']='1.2';self.assertEqual(self.step(b),'UNKNOWN')
 def test_namespace(self):
  self.j.add('other-feed',replace(self.s,source='OTHER'));self.step(confirm(self.s),gate());self.assertEqual(self.j.state('other-feed',self.s.setup_id)[0],'WAIT_RETEST')
 def test_equal_close(self):
  b=bar(ts(self.s.breakout_time)+Q,'1.1001','1.1003','1.10008','1.1002');self.assertFalse(retest(self.s,b)[0])
 def test_doji(self):
  b=bar(ts(self.s.breakout_time)+Q,'1.10025','1.10055','1.10020','1.10030');self.assertFalse(retest(self.s,b)[0])
 def test_atomic_failure(self):
  self.j.db.execute("CREATE TRIGGER fail_event BEFORE INSERT ON events BEGIN SELECT RAISE(ABORT,'simulated failure'); END")
  with self.assertRaises(sqlite3.IntegrityError):self.step(confirm(self.s),gate())
  self.assertEqual(self.j.state('test',self.s.setup_id)[0],'WAIT_RETEST');self.assertIsNone(self.candidate())
  self.j.db.execute('DROP TRIGGER fail_event');self.step(confirm(self.s),gate())
  self.assertEqual(self.j.state('test',self.s.setup_id)[0],'CONSUMED');self.assertIsNotNone(self.candidate())
 def test_restart_after_consumption(self):
  self.step(confirm(self.s),gate());x=self.candidate();self.j.db.close();self.j=Journal(self.path)
  self.assertEqual(self.step(confirm(self.s,2),gate()),'CONSUMED');self.assertEqual(x,self.candidate())
 def test_delayed_decision_evidence(self):
  b=confirm(self.s);t=ts(b['time'])+Q
  self.j.step('test',self.s.setup_id,b,decision_at=t+20,gate=gate());x=self.candidate()
  self.assertEqual(x['signal_timestamp'],iso(t+20));self.assertEqual(x['confirmation_closed_at'],iso(t))
 def test_arbitration(self):
  self.step(confirm(self.s),gate());x=self.candidate();y=json.loads(json.dumps(x));y['direction']='SHORT';y['setup_id']='short'
  self.assertEqual(arbitrate([y,x]),x)
  z=json.loads(json.dumps(x));z['snapshot']['breakout_time']=iso(ts(z['snapshot']['breakout_time'])+Q);z['setup_id']='new';z['score']='60'
  self.assertEqual(arbitrate([z,x]),z)
 def test_grade(self):
  names=('trend_strength','structure_quality','retest_quality','candle_quality','ema_alignment','atr_normalized')
  for n,g in [('0.39999','D'),('.4','C'),('.59999','C'),('.6','B'),('.79999','B'),('.8','A')]:self.assertEqual(score(dict.fromkeys(names,n),'1')[1],g)
if __name__=='__main__':unittest.main(verbosity=2)
