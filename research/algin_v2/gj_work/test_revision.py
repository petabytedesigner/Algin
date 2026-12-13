"""Synthetic contract regressions; no historical fitting, no broker."""
import copy,tempfile,unittest
from pathlib import Path
from fractions import Fraction as F
from research.algin_v2.g_work.test_g import T,candidate,quote
from research.algin_v2.g_work import replay,event_replay
from research.algin_v2.e_work import policy as e
from research.algin_v2.f_work import model as f
from .revision import exact_candle,dh,StableQuoteEngine,RevisionScenario,recovery_receipt,evaluate_recovery

class CandleTests(unittest.TestCase):
    def test_exact_boundaries_both_directions(self):
        for body,expected in [('0.1999',(True,False,F(1,10))),('0.20',(False,False,F(1,5))),
                              ('0.40',(False,False,F(1,2))),('0.50',(False,True,F(4,5))),
                              ('0.70',(False,True,F(4,5))),('0.7001',(False,True,F(1)))]:
            for long in (True,False):
                o=F(1) if long else F(1)+F(body);c=F(1)+F(body) if long else F(1)
                self.assertEqual(exact_candle(dh.bar(0,o,2,1,c)),expected)
        self.assertEqual(exact_candle(dh.bar(0,1,1,1,1)),(True,False,F(1,10)))
    def test_invalid_or_incomplete(self):
        for b in (dh.bar(0,1,2,1,3),dh.bar(0,1,2,1,2,False)):
            with self.assertRaises(ValueError):exact_candle(b)
    def test_observed_exact_doji(self):
        c=dh.bar(0,F('46551/40000'),F('58199/50000'),F('232741/200000'),F('116383/100000'))
        self.assertEqual(exact_candle(c),(False,False,F(1,5)))

class WaitTests(unittest.TestCase):
    def setUp(self):
        self.events=[];self.trace=[];self.ledger=replay.Ledger(self.events.append)
        self.r=StableQuoteEngine('R5',self.ledger,self.trace.append,[])
        self.r.start(T-1000,'10000');self.r.quote(quote(T-1,bid='1.1004',ask='1.1004'))
    def states(self):return [x['status'] for x in self.trace if x['kind']=='DECISION']
    def zero(self,t):self.r.quote(quote(t,bid='1.1004',ask='1.1004'))
    def test_zero_resets_preintent_then_one_reservation(self):
        self.r.signal(T,candidate());self.r.quote(quote(T+100));self.zero(T+500);self.r.quote(quote(T+600));self.r.quote(quote(T+1599))
        self.assertFalse(self.r.active);self.assertFalse(f.active(self.ledger.state));self.assertEqual(self.ledger.seq,1)
        self.r.quote(quote(T+1600));self.assertIsNotNone(self.r.pending)
        self.assertEqual(self.r.pending['ready'],T+2600)
        self.assertEqual(self.states(),['WAIT_STARTED','WAIT_POSITIVE_OBSERVED','WAIT_RESET_ZERO','WAIT_POSITIVE_OBSERVED','WAIT_STABLE_OBSERVED','RESERVED_MODELED'])
        self.r.quote(quote(T+2600));self.assertIsNotNone(self.r.position)
        self.assertEqual(sum(x['kind']=='CANDIDATE' for x in self.trace),1)
    def test_once_reserved_zero_cancels_never_retries(self):
        self.r.signal(T,candidate());self.r.quote(quote(T+100));self.r.quote(quote(T+1100));self.zero(T+1200)
        self.r.quote(quote(T+3000));self.r.quote(quote(T+4000))
        self.assertIsNone(self.r.wait);self.assertFalse(self.r.active);self.assertFalse(f.active(self.ledger.state))
        self.assertEqual(self.states().count('RESERVED_MODELED'),1);self.assertEqual(self.states()[-1],'NO_ENTRY_UNUSABLE_QUOTE')
    def test_gap_cannot_prove_readiness(self):
        self.r.signal(T,candidate());self.r.quote(quote(T+100));self.r.quote(quote(T+21000))
        self.assertFalse(self.r.active);self.assertIn('WAIT_RESET_GAP',self.states())
        self.r.quote(quote(T+22000));self.assertIsNotNone(self.r.pending)
    def test_strict_exclusive_expiry(self):
        self.r.signal(T,candidate());self.r.quote(quote(T+1799000));self.r.quote(quote(T+1800000))
        self.assertEqual(self.states()[-1],'WAIT_EXPIRED');self.assertFalse(self.r.active);self.assertIsNone(self.r.wait)
    def test_wide_positive_terminal(self):
        self.r.signal(T,candidate());self.r.quote(quote(T+100,bid='1.1000',ask='1.1010'));self.r.quote(quote(T+3000))
        self.assertEqual(self.states(),['WAIT_STARTED','WAIT_SPREAD_TOO_WIDE']);self.assertFalse(self.r.active)
    def test_loss_lock_stays_blocked(self):
        self.ledger.state['streak']=3;self.r.signal(T,candidate());self.r.quote(quote(T+100));self.r.quote(quote(T+1100))
        self.assertEqual(self.states()[-1],'LOSS_STREAK_LIMIT');self.assertFalse(self.r.active)
        self.assertEqual(self.ledger.state['streak'],3)
    def test_crossed_ordering_and_same_timestamp(self):
        self.r.signal(T,candidate());self.r.quote(quote(T));self.assertEqual(self.states(),['WAIT_STARTED'])
        with self.assertRaises(ValueError):self.r.quote(quote(T+1,bid='1.1005',ask='1.1004'))
        self.r.quote(quote(T+2));self.r.quote(quote(T+2,ordinal=1));self.assertFalse(self.r.active)
        with self.assertRaises(ValueError):self.r.quote(quote(T+2,ordinal=1))
    def test_supersession_and_horizon(self):
        self.r.signal(T,candidate());self.r.quote(quote(T+100));self.zero(T+899999);self.r.signal(T+900000,candidate(T+900000,'b'))
        self.assertIn('WAIT_SUPERSEDED',self.states());self.r.end(T+901000)
        self.assertEqual(self.states()[-1],'WAIT_HORIZON');self.assertFalse(self.r.active)

class RecoveryTests(unittest.TestCase):
    def test_no_mutation_and_no_automatic_rearm(self):
        with tempfile.TemporaryDirectory() as t:
            s=RevisionScenario('S0',[],Path(t)/'log');s.call('start',T,'10000');s.ledger.state['streak']=3
            before=copy.deepcopy(s.ledger.state);receipt=recovery_receipt(s)
            self.assertEqual(receipt['status'],'SHADOW_VALIDATION_ONLY');self.assertEqual(receipt,recovery_receipt(s))
            self.assertEqual(before,s.ledger.state)
            for independent,verified,n in [(False,False,100),(True,False,100),(False,True,100),(True,True,29),(True,True,30)]:
                d=evaluate_recovery(receipt,{'closed':n},independent_holdout=independent,verified_provenance=verified)
                self.assertFalse(d['authorization']);self.assertFalse(d['can_rearm'])
            self.assertEqual(before,s.ledger.state)
            s.ledger.state['halt']='UNKNOWN';r=recovery_receipt(s);self.assertEqual(r['status'],'HARD_LOCK')
            self.assertEqual(evaluate_recovery(r,{'closed':100},independent_holdout=True,verified_provenance=True)['status'],'NO_REVIEW_LOCK_OR_UNRECONCILED')
    def test_stress_context_does_not_leak(self):
        with tempfile.TemporaryDirectory() as t:
            s=RevisionScenario('R4C1',[],Path(t)/'log',True,'C1');before=(replay.POLICY,replay.COSTS,e.POLICY,event_replay.POLICY)
            s.call('start',T-1000,'10000');s.call('quote',quote(T-1));s.call('signal',T,candidate())
            self.assertEqual(before,(replay.POLICY,replay.COSTS,e.POLICY,event_replay.POLICY));self.assertEqual(s.policy.exit_slip_pips,'2')

if __name__=='__main__':unittest.main()
