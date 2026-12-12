"""S3/S12 temporal and capital invariants."""
import unittest
from fractions import Fraction as F
from research.algin_v2.g_work.test_g import T,candidate,quote
from research.algin_v2.g_work import replay,inputs
from research.algin_v2.f_work import model as f
from .followup import WaitQuoteEngine,arm_cross,mature_cross,dh

class WaitTests(unittest.TestCase):
    def setUp(self):
        self.events=[];self.trace=[]
        self.ledger=replay.Ledger(self.events.append)
        self.r=WaitQuoteEngine(self.ledger,self.trace.append,[])
        self.r.start(T-1000,'10000')
        self.r.quote(quote(T-1,bid='1.1004',ask='1.1004'))
    def states(self):
        return [x['status'] for x in self.trace if x['kind']=='DECISION']
    def test_observation_no_risk_and_one_recheck(self):
        self.r.signal(T,candidate());self.assertIsNotNone(self.r.wait)
        self.assertFalse(f.active(self.ledger.state));self.assertFalse(self.r.active)
        self.assertEqual([x['event']['kind'] for x in self.events],['START'])
        self.r.quote(quote(T,ordinal=1));self.assertIsNotNone(self.r.wait) # same ms not eligible
        self.r.quote(quote(T+500,bid='1.1004',ask='1.1004'));self.assertIsNotNone(self.r.wait)
        self.r.quote(quote(T+1000));self.assertIsNone(self.r.wait);self.assertIsNotNone(self.r.pending)
        self.assertEqual(self.r.pending['ready'],T+2000)
        self.assertEqual(sum(x['kind']=='CANDIDATE' for x in self.trace),1)
        self.r.quote(quote(T+2000));self.assertIsNotNone(self.r.position)
        self.assertEqual(self.states()[:3],['WAIT_STARTED','WAIT_READY','RESERVED_MODELED'])
    def test_expiry_exclusive(self):
        self.r.signal(T,candidate());self.r.quote(quote(T+1800000))
        self.assertEqual(self.states(),['WAIT_STARTED','WAIT_EXPIRED'])
        self.assertFalse(self.r.active);self.assertIsNone(self.r.wait);self.assertFalse(f.active(self.ledger.state))
    def test_first_wide_positive_is_terminal(self):
        self.r.signal(T,candidate());self.r.quote(quote(T+1000,bid='1.1000',ask='1.1010'))
        self.r.quote(quote(T+2000));self.assertEqual(self.states(),['WAIT_STARTED','WAIT_READY','SPREAD_TOO_WIDE'])
        self.assertFalse(self.r.active);self.assertIsNone(self.r.wait)
    def test_loss_lock_rechecked(self):
        self.ledger.state['streak']=3 # isolated synthetic gate fixture only
        self.r.signal(T,candidate());self.r.quote(quote(T+1000))
        self.assertEqual(self.states(),['WAIT_STARTED','WAIT_READY','LOSS_STREAK_LIMIT'])
        self.assertFalse(f.active(self.ledger.state))
    def test_new_signal_supersedes_instead_of_retries(self):
        self.r.signal(T,candidate())
        self.r.quote(quote(T+899999,bid='1.1004',ask='1.1004'))
        self.r.signal(T+900000,candidate(T+900000,'b'))
        self.assertEqual(self.states(),['WAIT_STARTED','WAIT_SUPERSEDED','WAIT_STARTED'])
        self.assertEqual(self.r.wait['candidate']['setup_id'],candidate(T+900000,'b')['setup_id'])
        self.r.end(T+901000);self.assertEqual(self.states()[-1],'WAIT_HORIZON')
    def test_stale_zero_not_waited(self):
        self.r.signal(T+21000,candidate())
        self.assertEqual(self.states(),['QUOTE_STALE']);self.assertIsNone(self.r.wait)

def levels(h):return [(int(F(b['high'])*200000000),int(F(b['low'])*200000000)) for b in h]
def history(direction='LONG'):
    p=F('1.101');h=[]
    for i in range(50):
        o,c=F('1.1000'),F('1.1000')
        hi,lo=F('1.1005'),F('1.0995')
        if i==40:hi=p
        if i==49:c=p+F('0.000001');hi=c+F('0.00001')
        if direction=='SHORT':o,c,hi,lo=3-o,3-c,3-lo,3-hi
        h.append(dh.bar(i*dh.Q,o,hi,lo,c))
    return h

class GradualTests(unittest.TestCase):
    def test_both_directions_freeze_atr_and_mature_only_next_closed_bar(self):
        for direction in ('LONG','SHORT'):
            h=history(direction);w=arm_cross(h,levels(h),direction);self.assertIsNotNone(w)
            self.assertIsNone(dh.discover(h,'EUR_USD',direction,'MT5_CANDIDATE','d'))
            p,ar=F(w['pivot']),F(w['atr_ref']);sgn=1 if direction=='LONG' else -1
            c=p+sgn*ar/10;b=dh.bar(50*dh.Q,F(h[-1]['close']),max(c,F(h[-1]['close']))+F('.0001'),min(c,F(h[-1]['close']))-F('.0001'),c)
            s,reason=mature_cross(h+[b],levels(h+[b]),w,'d')
            self.assertEqual(reason,'GRADUAL_BREAKOUT');self.assertEqual(s.atr_ref,w['atr_ref'])
            self.assertEqual(s.breakout_time,b['time']);self.assertEqual(s.pivot_time,w['pivot_time'])
            self.assertEqual(dh.ts(s.expires_at),dh.ts(b['time'])+5*dh.Q)
            self.assertNotEqual(s.atr_ref,s.atr_breakout)
    def test_no_maturity_on_equal_buffer_or_gap(self):
        h=history();w=arm_cross(h,levels(h),'LONG');p,ar=F(w['pivot']),F(w['atr_ref'])
        c=p+ar/20;o=F(h[-1]['close']);b=dh.bar(50*dh.Q,o,c+F('.0001'),o-F('.0001'),c)
        self.assertEqual(mature_cross(h+[b],levels(h+[b]),w,'d')[1],'BUFFER_NOT_CLEARED')
        b=dict(b,time=dh.iso(51*dh.Q))
        self.assertEqual(mature_cross(h+[b],levels(h+[b]),w,'d')[1],'CROSS_NOT_CONTIGUOUS')
    def test_maturity_rejects_changed_pivot(self):
        h=history();w=arm_cross(h,levels(h),'LONG');w=dict(w,pivot_time=dh.iso(39*dh.Q))
        c=F(w['pivot'])+F(w['atr_ref'])/10;o=F(h[-1]['close'])
        b=dh.bar(50*dh.Q,o,c+F('.0001'),o-F('.0001'),c)
        self.assertEqual(mature_cross(h+[b],levels(h+[b]),w,'d')[1],'PIVOT_CHANGED')

if __name__=='__main__':unittest.main()
