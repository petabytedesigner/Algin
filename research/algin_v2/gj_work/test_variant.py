"""Unit invariants for isolated GJ.3 variants."""
import tempfile, unittest
from pathlib import Path
from fractions import Fraction as F
from research.algin_v2.g_work.test_g import T,candidate,quote
from research.algin_v2.g_work import replay,event_replay
from research.algin_v2.e_work import policy as e
from .variant_study import Scenario
from .variant_scan import depth_retest,dh
from types import SimpleNamespace

class Tests(unittest.TestCase):
    def test_depth_boundary_and_invalidation(self):
        s=SimpleNamespace(low='1',high='2',direction='LONG')
        b=dh.bar(0,F(19,10),F(23,10),F(3,2),F(22,10))
        self.assertFalse(dh.retest(s,b)[0])
        self.assertTrue(depth_retest(s,b,F(1,2))[0])
        self.assertFalse(depth_retest(s,dh.bar(0,F(19,10),F(23,10),F(149,100),F(22,10)),F(1,2))[0])
    def test_replay_baseline_parity_and_target(self):
        with tempfile.TemporaryDirectory() as t:
            base=Scenario('S0',[],Path(t)/'decisions')
            two=Scenario('S14',[],Path(t)/'decisions')
            ledger=replay.Ledger(lambda x:None)
            orig=event_replay.EventReplay(ledger,lambda x:None,[])
            for r in (base.engine,two.engine,orig):
                r.start(T-1000,'10000');r.quote(quote(T-1));r.signal(T,candidate())
            self.assertEqual(ledger.digest,base.ledger.digest)
            for k in ('units','stop','reserved_risk_home'):
                self.assertEqual(base.engine.pending['plan'][k],two.engine.pending['plan'][k])
            self.assertNotEqual(base.engine.pending['plan']['target_gross'],two.engine.pending['plan']['target_gross'])
            for r in (base.engine,two.engine,orig):r.quote(quote(T+1000))
            self.assertEqual(ledger.digest,base.ledger.digest)
    def test_context_restored(self):
        with tempfile.TemporaryDirectory() as t:
            orig=(e.POLICY,e.POLICY_SHA,replay.POLICY,replay.COSTS,event_replay.POLICY)
            s=Scenario('C1',[],Path(t)/'decisions')
            with s.context():
                self.assertEqual(replay.POLICY.exit_slip_pips,'2')
                self.assertEqual(replay.COSTS['exit_slippage_pips'],'2')
            self.assertEqual(orig,(e.POLICY,e.POLICY_SHA,replay.POLICY,replay.COSTS,event_replay.POLICY))
    def test_retrospective_mask_is_deny_only(self):
        with tempfile.TemporaryDirectory() as t:
            w=[(replay.stamp(T-1000),replay.stamp(T+1000))]
            s=Scenario('M10',w,Path(t)/'decisions')
            s.call('start',T-1000,'10000');s.call('quote',quote(T-1));s.call('signal',T,candidate())
            self.assertEqual(s.decisions['NEWS_WINDOW_RETROSPECTIVE'],1)
            self.assertIsNone(s.engine.pending)

if __name__=='__main__':unittest.main()
