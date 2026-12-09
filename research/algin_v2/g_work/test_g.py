import json
import tempfile
import unittest
from unittest.mock import patch
from fractions import Fraction
from dataclasses import asdict
from pathlib import Path
from datetime import datetime, timezone, timedelta
from decimal import Decimal as D
from research.algin_v2.e_work import policy as e
from research.algin_v2.f_work import model as f
from research.algin_v2.ee_work import model as ee
from . import inputs, run
from .replay import Ledger, Replay, POLICY, stamp
from .signals import Scanner, dh

T=inputs.millis(datetime(2023,1,4,10,tzinfo=timezone.utc))


def candidate(t=T,tag='a',direction='LONG'):
    return dict(setup_id='algin-setup-'+tag*40,direction=direction,grade='B',score='74',
        snapshot={'low':'1.0998','high':'1.1002'},confirmation={'time':stamp(t-900000)},
        confirmation_closed_at=stamp(t),decision_time=stamp(t),atr_confirmation='1/1000')


def quote(t=T,ordinal=0,bid='1.1004',ask='1.1005'):
    return (t,ordinal,bid,ask,6)


class ReplayTests(unittest.TestCase):
    def setUp(self):
        self.events=[]
        self.trace=[]
        self.ledger=Ledger(self.events.append)
        self.engine=Replay(self.ledger,self.trace.append,[])
        self.engine.start(T-1000,'10000')
        self.engine.quote(quote(T-1))

    def reserve(self):
        self.engine.signal(T,candidate())
        self.assertIsNotNone(self.engine.pending,self.trace)

    def fill(self):
        self.reserve()
        self.engine.quote(quote(T+1000))
        self.assertIsNotNone(self.engine.position,self.trace)

    def test_real_e_f_account_and_ee_math(self):
        self.fill()
        p=self.engine.position['plan']
        target=D(p['target_gross'])
        self.engine.quote(quote(T+2000,bid=str(target),ask=str(target+D('.0001'))))
        closed=self.ledger.state['closed'][0]
        units=abs(D(p['units']))
        entry=ee.modeled_entry(D('1.1004'),D('1.1005'),'LONG',POLICY)
        net=(target-entry)*units-2*ee.modeled_fee(units,POLICY)
        self.assertEqual(closed['net'],net)
        self.assertEqual(self.ledger.state['balance'],D(10000)+net)
        t=T+900000
        self.engine.quote(quote(t-1))
        self.engine.signal(t,candidate(t,'b'))
        self.assertEqual(D(self.engine.pending['plan']['capital']),D(10000)+net)
        self.assertEqual(D(self.engine.pending['plan']['reserved_risk_home']),(D(10000)+net)*D('.005'))

    def test_actual_latency_and_ordinal(self):
        self.reserve()
        self.engine.quote(quote(T+999))
        self.assertIsNone(self.engine.position)
        self.engine.quote(quote(T+1000))
        self.assertIsNotNone(self.engine.position)
        target=D(self.engine.position['plan']['target_gross'])
        self.engine.quote(quote(T+1000,ordinal=1,bid=str(target),ask=str(target+D('.0001'))))
        self.assertIsNone(self.engine.position)
        with self.assertRaises(ValueError):
            self.engine.quote(quote(T+1000,ordinal=1))

    def test_gap_preserves_reservation_and_excludes_future(self):
        self.fill()
        self.engine.quote(quote(T+22000))
        self.assertEqual(self.engine.halted['reason'],'QUOTE_GAP')
        self.assertIsNotNone(self.ledger.state['trade'])
        self.assertTrue(D(f.snap(self.ledger.state)['reserved_risk'])>0)
        self.engine.signal(T+900000,candidate(T+900000,'b'))
        self.assertEqual(self.trace[-1]['status'],'EXCLUDED_AFTER_HALT')

    def test_bad_quote_does_not_release_position(self):
        self.fill()
        self.engine.quote(quote(T+2000,bid='1.1',ask='1.1'))
        self.assertEqual(self.engine.halted['reason'],'UNUSABLE_QUOTE')
        self.assertEqual(self.engine.halted['source_quote'],dict(time=stamp(T+2000),ordinal=0,bid='1.1',ask='1.1',raw_flags=6))
        self.assertEqual(self.trace[-1]['source_quote'], self.engine.halted['source_quote'])
        self.assertEqual(self.ledger.state['closed'],[])

    def test_expired_before_later_quote(self):
        self.reserve()
        self.engine.quote(quote(T+22000))
        self.assertIsNone(self.engine.position)
        self.assertIsNone(self.engine.pending)
        self.assertEqual(self.trace[-1]['status'],'NO_ENTRY_STALE_QUOTE')

    def test_fill_reevaluates_session_quote(self):
        self.reserve()
        self.engine.quote(quote(T+1000,bid='1.1',ask='1.10030'))
        self.assertIsNone(self.engine.position)
        self.assertEqual(self.trace[-1]['status'],'FILL_SPREAD_TOO_WIDE')

    def test_historical_clock_and_strict_are_explicit(self):
        req=self.engine.request(candidate(),T,quote(T))
        self.assertEqual(e.evaluate(req)['status'],'PREVIEW')
        req['signal']['clock']='SYNTHETIC_UTC'
        self.assertEqual(e.evaluate(req)['first_reason'],'CANDLE_UNVERIFIED')
        req=self.engine.request(candidate(),T,quote(T))
        req['quote']['tradeable']=True
        self.assertEqual(e.evaluate(req)['first_reason'],'TRADEABILITY_UNKNOWN')
        req=self.engine.request(candidate(),T,quote(T))
        req['profile']='RESEARCH_STRICT_10'
        self.assertEqual(e.evaluate(req)['first_reason'],'NEWS_UNKNOWN')

    def test_f_event_replay_parity(self):
        self.fill()
        state=self.engine.state()
        ledger=Ledger(lambda x:None)
        for r in self.events:
            f.apply(ledger.state,r['event'])
            ledger.seq+=1
            ledger.digest=f.digest([ledger.digest,ledger.seq,r['event']])
        self.assertEqual(ledger.digest,self.ledger.digest)
        restored=Replay(ledger,lambda r:None,[],state=json.loads(f.encode(state)))
        p=self.engine.position['plan']
        target=D(p['target_gross'])
        q=quote(T+2000,bid=str(target),ask=str(target+D('.0001')))
        restored.quote(q)
        self.engine.quote(q)
        self.assertEqual(ledger.state,self.ledger.state)
        self.assertEqual(ledger.digest,self.ledger.digest)

    def test_midnight_before_quote_and_unknown_gap(self):
        day=inputs.millis(datetime(2023,1,5,tzinfo=timezone.utc))
        self.engine.advance(day)
        self.assertEqual(self.ledger.state['day'],'2023-01-05')
        self.assertEqual(self.ledger.state['day_start_nav'],D(10000))


class InputsAndCheckpointTests(unittest.TestCase):
    def test_manifest_sources_and_totals(self):
        m=inputs.load_manifest()
        self.assertEqual(len(m['months']),46)
        self.assertEqual(sum(r['rows'] for r in m['months']),105035436)
        self.assertEqual(sum(r['bars'] for r in m['months']),95235)

    def test_raw_clock_rejects_ambiguity(self):
        raw=lambda x: int((datetime.fromisoformat(x)-inputs.EPOCH).total_seconds()*1000)
        self.assertEqual(inputs.instant(inputs.utc_ms(raw('2023-01-04T12:00:00'))).hour,10)
        self.assertEqual(inputs.instant(inputs.utc_ms(raw('2023-07-04T12:00:00'))).hour,9)
        for s in ('2023-03-26T03:00:00','2023-10-29T03:00:00'):
            with self.assertRaises(ValueError):
                inputs.utc_ms(raw(s))

    def test_one_byte_change(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'input'
            p.write_bytes(b'abc')
            digest=inputs.sha(p)
            p.write_bytes(b'abd')
            with self.assertRaises(ValueError):
                inputs.checked(p,digest)

    def test_checkpoint_restore_rejects_hole_and_tampering(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            month='2023-01'
            folder=root/month
            folder.mkdir()
            events=[]
            ledger=Ledger(events.append)
            t=inputs.month_boundary(month)
            ledger.event('START',t,balance='10000')
            (folder/'events.jsonl').write_text(''.join(f.encode(x)+'\n' for x in events))
            (folder/'decisions.jsonl').write_text('')
            run.write_json(folder/'state.json',dict(engine={'clock':inputs.month_boundary('2023-02')},scanner={}))
            run.write_json(folder/'summary.json',{'month':month})
            files={p.name:inputs.sha(p) for p in folder.iterdir()}
            run.write_json(folder/'checkpoint.json',dict(month=month,identity='identity',parent='identity',
                files=files,ledger_seq=ledger.seq,ledger_sha256=ledger.digest))
            tail=inputs.sha(folder/'checkpoint.json')
            restored,*_=run.restore(root,'identity',['2023-01','2023-02'],tail)
            self.assertEqual(restored.digest,ledger.digest)
            (folder/'decisions.jsonl').write_text('tampered')
            with self.assertRaises(ValueError):
                run.restore(root,'identity',['2023-01','2023-02'],tail)
            folder.rename(root/'2023-02')
            with self.assertRaises(ValueError):
                run.restore(root,'identity',['2023-01','2023-02'],tail)

    def test_scanner_terminal_denial_has_dh_journal_evidence(self):
        scanner=Scanner('a'*64)
        t=int((datetime(2023,1,4,12)-inputs.EPOCH).total_seconds()*1000)
        trace=[]
        def feed(i, *prices):
            integers=[int(Fraction(p)*200000000) for p in prices]
            return scanner.feed([t+i*900000,*integers,10,0,0,0,0],trace.append)
        for i in range(50):
            feed(i, *('1.0995','1.1000','1.0990','1.0995') if i==46
                 else ('1.0994','1.0999','1.0989','1.0994'))
        feed(50,'1.0994','1.1005','1.0994','1.1003')
        self.assertEqual(trace[-1]['kind'],'BREAKOUT')
        with patch('research.algin_v2.g_work.signals.confirmation_gate',return_value={'status':'TREND_OR_RESET'}):
            self.assertIsNone(feed(51,'1.10025','1.10050','1.10008','1.10045'))
        event=trace[-1]
        self.assertEqual((event['kind'],event['reason'],event['denial']),
                         ('CONSUMED','RETEST_VALID','TREND_OR_RESET'))
        self.assertFalse(event['candidate'])
        self.assertEqual(event['dh_event']['gate']['status'],'TREND_OR_RESET')

    def test_scanner_checkpoint_and_warmup(self):
        scanner=Scanner('a'*64)
        t=int((datetime(2023,1,4,12)-inputs.EPOCH).total_seconds()*1000)
        trace=[]
        for i in range(49):
            row=[t+i*900000,220000000,220100000,219900000,220000000,10,0,0,0,0]
            self.assertIsNone(scanner.feed(row,trace.append))
        saved=json.loads(f.encode(scanner.state()))
        restored=Scanner('a'*64,saved)
        self.assertEqual(restored.state(),scanner.state())
        row=[t+49*900000,220000000,220100000,219900000,220000000,10,10,0,0,0]
        self.assertIsNone(restored.feed(row,trace.append))
        self.assertEqual(restored.history,[])


if __name__=='__main__':
    unittest.main(verbosity=2)
