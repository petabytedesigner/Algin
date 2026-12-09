"""Offline characterization tests. Run with PYTHONPATH to the pinned repository.
Only pure modules; never import main or invoke broker, network, or operational scans.
Tests record baseline behavior, not acceptance of proposed behavior.
"""
import unittest
from strategy.breakout_retest import BreakoutRetest
from strategy.retest_engine import RetestEngine
from strategy.structure_engine import StructureEngine, SwingPoint
from risk.scoring_engine import ScoringEngine
from strategy.pattern_filters import PatternFilters

def candle(o,h,l,c): return dict(open=o,high=h,low=l,close=c)
def long_history():
    a=[candle(1.0998,1.0999,1.0997,1.0998) for _ in range(20)]
    a[10]=candle(1.0998,1.1000,1.0997,1.0998)
    a[17]=candle(1.0998,1.10040,1.0997,1.10030)
    a[18]=candle(1.1003,1.1004,1.10025,1.1003)
    a[19]=candle(1.10015,1.10030,1.10010,1.10025)
    return a

def mirror(c): return dict(open=2.2-c['open'],close=2.2-c['close'],high=2.2-c['low'],low=2.2-c['high'])

class Baseline(unittest.TestCase):
    def setUp(self): self.b=BreakoutRetest(); self.r=RetestEngine(); self.s=ScoringEngine()
    def test_long_shallow_accept(self):
        self.assertIsNotNone(self.b.confirm(long_history(),'LONG',.001))
    def test_short_shallow_accept(self):
        self.assertIsNotNone(self.b.confirm([mirror(c) for c in long_history()],'SHORT',.001))
    def test_pivot_touch_reject_both(self):
        c=candle(1.10015,1.10030,1.10000,1.10025)
        self.assertIsNone(self.b._qualifying_retest(c,'LONG',1.0998,1.1002))
        self.assertIsNone(self.b._qualifying_retest(mirror(c),'SHORT',1.0998,1.1002))
    def test_edge_touch(self):
        c=candle(1.1002,1.10032,1.1002,1.1003)
        self.assertEqual(self.b._qualifying_retest(c,'LONG',1.0998,1.1002),1.0)
    def test_exact_decimal_30_percent_float_bug(self):
        c=candle(1.10015,1.10027,1.10008,1.10025)
        self.assertGreater((1.1002-1.10008)/(1.1002-1.0998),.30)
        self.assertIsNone(self.b._qualifying_retest(c,'LONG',1.0998,1.1002))
        self.assertFalse(self.r.check_retest(c,1.0998,1.1002,'LONG').is_valid)
    def test_atr_changes_past_zone(self):
        a=long_history()
        x=self.b.confirm(a,'LONG',.001); y=self.b.confirm(a,'LONG',.0005)
        self.assertEqual(x.breakout_index,y.breakout_index)
        self.assertNotEqual(x.zone_high,y.zone_high)
        self.assertIsNone(self.b.confirm(a,'LONG',.002))
    def test_gradual_reject(self):
        a=long_history();a[16]=candle(1.0998,1.10004,1.0997,1.10003)
        self.assertIsNone(self.b.confirm(a,'LONG',.001))
    def test_wick_engines_disagree(self):
        c=candle(1.10016,1.1008,1.1001,1.10026)
        self.assertIsNotNone(self.b._qualifying_retest(c,'LONG',1.0998,1.1002))
        self.assertFalse(self.r.check_retest(c,1.0998,1.1002,'LONG').is_valid)
    def test_invalid_earlier_wick_consumes_baseline(self):
        a=long_history();a[18]=candle(1.10016,1.1008,1.1001,1.10026)
        self.assertIsNone(self.b.confirm(a,'LONG',.001))
    def test_first_retest_consumes(self):
        a=long_history();a[18]=a[19].copy()
        self.assertIsNone(self.b.confirm(a,'LONG',.001))
    def test_four_bar_expiry(self):
        a=long_history(); last=a.pop(); neutral=candle(1.1003,1.1004,1.10025,1.1003)
        a.extend([neutral,neutral,last]);self.assertIsNotNone(self.b.confirm(a,'LONG',.001))
        a.insert(-1,neutral);self.assertIsNone(self.b.confirm(a,'LONG',.001))
    def test_invalidation(self):
        a=long_history();a[18]=candle(1.1001,1.1002,1.0996,1.0997)
        self.assertIsNone(self.b.confirm(a,'LONG',.001))
    def test_unknown_structural_trend_bos(self):
        swings=[SwingPoint(2,1.1,True)]
        self.assertEqual(StructureEngine()._detect_breaks([dict(close=1.0999)]*5+[dict(close=1.1001)],swings),(True,False,'UP'))
    def test_choch(self):
        swings=[SwingPoint(1,1.11,True),SwingPoint(2,1.10,False),SwingPoint(3,1.105,True),SwingPoint(4,1.095,False)]
        candles=[dict(close=1.10)]*5+[dict(close=1.104),dict(close=1.106)]
        self.assertEqual(StructureEngine()._detect_breaks(candles,swings),(True,True,'UP'))
    def test_spacing_boundaries(self):
        e=StructureEngine()
        for n,v in [(0,.4),(4,.4),(5,.7),(9,.7),(10,1.)]:
            self.assertEqual(e._structure_quality([SwingPoint(2,1.1,True),SwingPoint(2+n,1.09,False)]),v)
    def test_grade_boundaries(self):
        for x,g in [(0,'D'),(39.999,'D'),(40,'C'),(59.999,'C'),(60,'B'),(79.999,'B'),(80,'A'),(100,'A')]:
            self.assertEqual(self.s.grade_from_score(x),g)
    def test_optional_metric_and_penalty(self):
        m={k:1. for k in self.s._WEIGHTS if k!='liquidity_sweep'}
        self.assertEqual(self.s.score(m),100)
        m['pattern_quality']=.85**2;self.assertAlmostEqual(self.s.score(m),72.25)
        m['pattern_quality']=.85**3;self.assertAlmostEqual(self.s.score(m),61.4125)
        m['liquidity_sweep']=0.;self.assertAlmostEqual(self.s.score(m),6/7*100*.85**3)
        m.pop('trend_strength')
        with self.assertRaises(ValueError):self.s.score(m)
    def test_reset(self): self.assertEqual(self.s.score({'in_reset_zone':True}),0)
if __name__=='__main__': unittest.main(verbosity=2)
