"""Regression: only research position handling changes; strict remains default."""
import json
import unittest
from decimal import Decimal as D
from datetime import datetime, timezone
from .test_g import T, candidate, quote
from .replay import Ledger, Replay, POLICY
from .event_replay import EventReplay, MODEL
from .inputs import millis
from research.algin_v2.f_work import model as f

class EventTests(unittest.TestCase):
    def setUp(self):
        self.events=[]; self.trace=[]
        self.l=Ledger(self.events.append)
        self.r=EventReplay(self.l,self.trace.append,[])
        self.r.start(T-1000,'10000')
        self.r.quote(quote(T-1))

    def fill(self):
        self.r.signal(T,candidate())
        self.r.quote(quote(T+1000))
        self.assertIsNotNone(self.r.position)

    def close(self,t):
        target=D(self.r.position['plan']['target_gross'])
        self.r.quote(quote(t,bid=str(target),ask=str(target+D('.0001'))))

    def reasons(self):
        return [x['reason'] for x in self.trace if x['kind']=='QUOTE_QUALITY']

    def test_zero_is_not_mark_fill_or_release(self):
        self.fill()
        before=self.l.seq
        risk=f.snap(self.l.state)['reserved_risk']
        self.r.quote(quote(T+2000,bid='1.1004',ask='1.1004'))
        self.assertEqual(self.l.seq,before)
        self.assertEqual(f.snap(self.l.state)['reserved_risk'],risk)
        self.assertEqual(self.r.last_quote[0],T+2000)
        self.assertEqual(self.reasons(),['ZERO_SPREAD_OBSERVED'])
        self.close(T+2027)
        self.assertIsNone(self.r.position)
        self.assertEqual(len(self.l.state['closed']),1)

    def test_zero_touch_recorded_but_no_conditional_fill(self):
        self.fill()
        p=self.r.position['plan']
        self.r.quote(quote(T+2000,bid=p['stop'],ask=p['stop']))
        self.assertTrue(self.trace[-1]['stop_touched'])
        self.assertEqual(self.l.state['closed'],[])
        self.r.quote(quote(T+2100))
        self.assertIsNotNone(self.r.position)
        self.close(T+3000)

    def test_gap_logged_once_across_advances_and_resume(self):
        self.fill()
        self.r.advance(T+22000)
        self.r.advance(T+30000)
        self.assertEqual(self.reasons(),['RAW_GAP_OVER_20S'])
        self.assertIsNone(f.value(self.l.state,datetime.fromtimestamp((T+30000)/1000,timezone.utc))[0])
        state=json.loads(f.encode(self.r.state()))
        self.assertEqual(state['execution_model'],MODEL)
        self.r=EventReplay(self.l,self.trace.append,[],state=state)
        self.close(T+52000)
        self.assertEqual(self.reasons(),['RAW_GAP_OVER_20S','RAW_GAP_ENDED'])
        self.assertEqual([x['gap_ms'] for x in self.trace if x.get('reason')=='RAW_GAP_ENDED'],[51000])
        self.assertIsNone(self.r.halted)

    def test_next_tick_through_stop_uses_observed_price(self):
        self.fill()
        p=self.r.position['plan']
        bid=D(p['stop'])-D('.0004')
        self.r.quote(quote(T+52000,bid=str(bid),ask=str(bid+D('.0001'))))
        ex=[x['event'] for x in self.events if x['event']['kind']=='REDUCE'][0]
        self.assertEqual(D(ex['price']),bid-D('.0001'))
        self.assertIsNone(self.r.position)

    def test_pending_strict_and_zero_latest_quote(self):
        self.r.signal(T,candidate())
        self.r.quote(quote(T+200,bid='1.1',ask='1.1'))
        self.assertIsNone(self.r.pending)
        self.assertEqual(self.trace[-1]['status'],'NO_ENTRY_UNUSABLE_QUOTE')
        self.r.signal(T+900000,candidate(T+900000,'b'))
        self.assertIsNone(self.r.pending)

    def test_pending_timeout_and_spread_cap_unchanged(self):
        self.r.signal(T,candidate())
        self.r.quote(quote(T+22000))
        self.assertEqual(self.trace[-1]['status'],'NO_ENTRY_STALE_QUOTE')
        t=T+900000
        self.r.quote(quote(t-1))
        self.r.signal(t,candidate(t,'b'))
        self.r.quote(quote(t+1000,bid='1.1',ask='1.10030'))
        self.assertEqual(self.trace[-1]['status'],'FILL_SPREAD_TOO_WIDE')

    def test_unknown_horizon_retains_risk(self):
        self.fill()
        self.r.end(T+52000)
        self.assertEqual(self.r.halted['reason'],'END_WITH_OPEN_POSITION')
        self.assertTrue(f.snap(self.l.state)['reserved_risk']>0)
        self.assertEqual(self.l.state['closed'],[])

    def test_integrity_failure_not_treated_as_zero(self):
        self.fill()
        with self.assertRaises(ValueError):
            self.r.quote(quote(T+2000,bid='1.2',ask='1.1'))
        with self.assertRaises(ValueError):
            self.r.quote(quote(T+2000,bid='0',ask='0'))

    def test_same_millisecond_order(self):
        self.fill()
        self.r.quote(quote(T+1000,ordinal=1,bid='1.1',ask='1.1'))
        with self.assertRaises(ValueError):
            self.r.quote(quote(T+1000,ordinal=1))

    def test_no_second_entry_during_uncertainty(self):
        self.fill()
        self.r.signal(T+900000,candidate(T+900000,'b'))
        self.assertEqual(self.trace[-1]['status'],'NO_ENTRY_POSITION_OR_PENDING')

    def test_rollover_freshness_does_not_invent_mark(self):
        self.fill()
        roll=self.r.next_rollover()
        self.r.advance(roll)
        self.assertIsNone(self.r.halted)
        self.assertEqual(self.r.position['rollovers'],1)
        self.assertIsNone(f.value(self.l.state,datetime.fromtimestamp(roll/1000,timezone.utc))[0])
        self.r.advance(self.r.next_rollover())
        self.r.advance(self.r.next_rollover())
        self.assertEqual(self.r.halted['reason'],'FINANCING_HORIZON_EXCEEDED')
