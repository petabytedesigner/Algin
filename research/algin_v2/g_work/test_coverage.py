import tempfile
import unittest
from pathlib import Path
from decimal import Decimal as D
from .coverage import Coverage, Episode, zero_quote
from .test_g import T, candidate, quote


class CoverageTests(unittest.TestCase):
    def test_zero_runs_positive_gaps_and_boundary(self):
        a = Coverage()
        q = [
            quote(T, bid='1.1', ask='1.10001'),
            quote(T+1000, bid='1.1', ask='1.10000000'),
            quote(T+1000, ordinal=1, bid='1.10000000', ask='1.10000000'),
            quote(T+2000, bid='1.10000000', ask='1.10000000'),
            quote(T+22000, bid='1.1', ask='1.10001'),
            quote(T+44000, bid='1.1', ask='1.10001'),
        ]
        for x in q[:3]:
            a.observe(x,zero_quote(x))
        first = a.finish_month()
        for x in q[3:]:
            a.observe(x,zero_quote(x))
        second = a.finish_month()
        self.assertEqual(a.all['zero'],3)
        self.assertEqual(a.all['positive'],3)
        self.assertEqual(a.all['zero_runs_started'],1)
        self.assertEqual(a.all['max_zero_run_ticks'],3)
        self.assertEqual(a.all['max_zero_run_span_ms'],1000)
        self.assertEqual(a.all['positive_gaps_with_zero_over_20s'],1)
        self.assertEqual(a.all['positive_gaps_without_zero_over_20s'],1)
        self.assertEqual(a.all['raw_gaps_over_20s'],1)
        self.assertEqual(first['counts']['zero'],2)
        self.assertEqual(second['counts']['zero'],1)

    def test_same_timestamp_order(self):
        a=Coverage()
        a.observe(quote(T),False)
        with self.assertRaises(ValueError):
            a.observe(quote(T),False)

    def test_independent_censoring_and_next_candidate(self):
        with tempfile.TemporaryDirectory() as temp:
            folder=Path(temp)
            bad=Episode(T,candidate(),quote(T-1),[],folder)
            bad.engine.quote(quote(T+1000))
            bad.engine.quote(quote(T+2000,bid='1.1',ask='1.1'))
            self.assertTrue(bad.done)
            x=bad.finish()
            self.assertEqual(x['status'],'CENSORED_UNKNOWN')
            self.assertIsNone(x['net'])
            self.assertIsNone(x['nav'])
            self.assertGreater(D(x['risk_reserved']),0)
            # A new independent account, not a reset of the censored account.
            t=T+900000
            good=Episode(t,candidate(t,'b'),quote(t-1),[],folder)
            good.engine.quote(quote(t+1000))
            p=good.engine.position['plan']
            target=D(p['target_gross'])
            good.engine.quote(quote(t+2000,bid=str(target),ask=str(target+D('.0001'))))
            y=good.finish()
            self.assertEqual(y['status'],'RESOLVED_MODELED')
            self.assertGreater(D(y['net']),0)
            self.assertEqual(y['risk_reserved'],'0')
            self.assertEqual(x['halt']['source_quote']['bid'],x['halt']['source_quote']['ask'])

    def test_no_quote_at_decision(self):
        with tempfile.TemporaryDirectory() as temp:
            ep=Episode(T,candidate(),None,[],Path(temp))
            self.assertTrue(ep.done)
            x=ep.finish()
            self.assertEqual(x['status'],'NO_ENTRY')
            self.assertEqual(x['final_decision'],'NO_ENTRY_NO_CAUSAL_QUOTE')
            self.assertIsNone(x['net'])

    def test_no_lookahead(self):
        with tempfile.TemporaryDirectory() as temp:
            with self.assertRaises(ValueError):
                Episode(T,candidate(),quote(T),[],Path(temp))


if __name__ == '__main__':
    unittest.main()
