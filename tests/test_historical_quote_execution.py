import unittest
from datetime import datetime, timezone, timedelta
from decimal import Decimal as D
from dataclasses import replace
from analytics.historical_quote_execution import Quote, ExecutionPolicy, replay

class QuoteExecutionTests(unittest.TestCase):
    def setUp(self):
        self.t=datetime(2024,1,3,12,tzinfo=timezone.utc)
        self.policy=ExecutionPolicy(D("2.5"),D("1"),timedelta(seconds=1),timedelta(seconds=10),D("1"),D("2"))
    def q(self,s,bid,ask):
        return Quote(self.t+timedelta(seconds=s),D(bid),D(ask))
    def run_case(self,quotes,**kw):
        args=dict(decision_time=self.t,direction="LONG",units=1000,stop="1.0990",target="1.1020",risk_budget_usd=10,policy=self.policy,entry_gate=lambda t: True,rollover_times=())
        args.update(kw)
        return replay(quotes,**args)
    def test_long_target_costs_once(self):
        r=self.run_case([self.q(0,"1.1000","1.1001"),self.q(1,"1.1000","1.1001"),self.q(3,"1.1021","1.1022")],rollover_times=[self.t+timedelta(seconds=2)])
        self.assertEqual(r["status"],"RESOLVED_MODELED_EXECUTION")
        self.assertEqual(D(r["gross_usd"]),D("1.8"))
        self.assertEqual(D(r["modeled_net_usd"]),D("-2.2"))
    def test_short_stop_gap(self):
        r=self.run_case([self.q(1,"1.1000","1.1001"),self.q(2,"1.1019","1.1020")],direction="SHORT",stop="1.1010",target="1.0980")
        self.assertEqual(r["trace"][-1]["event"],"SL")
        self.assertEqual(D(r["gross_usd"]),D("-2.2"))
    def test_entry_gate_at_fill_time(self):
        seen=[]
        r=self.run_case([self.q(1,"1.1000","1.1001")],entry_gate=lambda t: seen.append(t) or False)
        self.assertEqual(seen,[self.t+timedelta(seconds=1)])
        self.assertEqual(r["status"],"NO_ENTRY_GATE")
    def test_spread_and_risk(self):
        self.assertEqual(self.run_case([self.q(1,"1.1000","1.1003")])["status"],"NO_ENTRY_SPREAD")
        self.assertEqual(self.run_case([self.q(1,"1.1000","1.1001")],risk_budget_usd=1)["status"],"NO_ENTRY_RISK_BUDGET")
    def test_gap_and_stale(self):
        self.assertEqual(self.run_case([self.q(20,"1.1000","1.1001")])["status"],"NO_ENTRY_STALE_QUOTE")
        self.assertEqual(self.run_case([self.q(1,"1.1000","1.1001"),self.q(20,"1.1020","1.1021")])["status"],"UNRESOLVED_QUOTE_GAP")
    def test_calendar_only_checked_at_entry(self):
        seen=[]
        r=self.run_case([self.q(1,"1.1000","1.1001"),self.q(2,"1.1020","1.1021")],entry_gate=lambda t: seen.append(t) or True)
        self.assertEqual(len(seen),1)
        self.assertEqual(r["trace"][-1]["event"],"TP")
    def test_bad_input(self):
        with self.assertRaises(ValueError): self.run_case([self.q(1,"1.1001","1.1000")])
        with self.assertRaises(ValueError): self.run_case([],policy=replace(self.policy,commission_usd_per_side=D("-1")))
        with self.assertRaises(ValueError): self.run_case([self.q(1,"1.1000","1.1001"),self.q(1,"1.1000","1.1001")])

    def test_management_partial_and_be_once(self):
        from analytics.historical_quote_execution import ManagementPolicy
        from risk.trade_plan import InstrumentRules
        rules=InstrumentRules("EUR_USD","CURRENCY",-4,5,0,D("1"),D("1000000"),D("0"),D("0.05"))
        m=ManagementPolicy(rules,"A",D("1"),True,True)
        result=self.run_case([self.q(1,"1.1000","1.1001"),self.q(2,"1.1015","1.1016"),self.q(3,"1.1016","1.1017"),self.q(4,"1.1002","1.1003")],management=m)
        self.assertEqual([e["event"] for e in result["trace"]],["ENTRY","PARTIAL","BE","SL"])
        self.assertEqual(D(result["gross_usd"]),D("0.55"))
        self.assertEqual(D(result["commission_usd"]),D("3"))
        self.assertEqual(D(result["modeled_net_usd"]),D("-2.45"))

    def test_management_target_priority(self):
        from analytics.historical_quote_execution import ManagementPolicy
        from risk.trade_plan import InstrumentRules
        rules=InstrumentRules("EUR_USD","CURRENCY",-4,5,0,D("1"),D("1000000"),D("0"),D("0.05"))
        result=self.run_case([self.q(1,"1.1000","1.1001"),self.q(2,"1.1020","1.1021")],management=ManagementPolicy(rules,"A",D("1"),True,True))
        self.assertEqual([e["event"] for e in result["trace"]],["ENTRY","TP"])

    def test_realized_ledger_no_double_count(self):
        from analytics.historical_realized_ledger import RealizedLedger
        ledger=RealizedLedger(D("100"))
        result=self.run_case([self.q(1,"1.1000","1.1001"),self.q(2,"1.1020","1.1021")])
        ledger.consume("one",result)
        self.assertEqual(ledger.balance,D("99.8"))
        self.assertEqual(ledger.consecutive_losses,1)
        with self.assertRaises(ValueError): ledger.consume("one",result)
        with self.assertRaises(ValueError): ledger.consume("two",result)
        self.assertEqual(ledger.balance,D("99.8"))

    def test_unresolved_ledger_blocks(self):
        from analytics.historical_realized_ledger import RealizedLedger
        ledger=RealizedLedger(D("100"))
        ledger.consume("one",self.run_case([self.q(1,"1.1000","1.1001")]))
        self.assertTrue(ledger.blocked)
        self.assertEqual(ledger.balance,D("100"))
        with self.assertRaises(ValueError): ledger.consume("two",{})


class NavMarksTests(unittest.TestCase):
    def test_mark_to_market_and_close(self):
        from analytics.historical_nav import PositionMarks
        from analytics.historical_quote_execution import Quote, ExecutionPolicy, replay
        from datetime import datetime, timezone, timedelta
        from decimal import Decimal as D
        t=datetime(2024,1,3,12,tzinfo=timezone.utc)
        marks=PositionMarks(D("1000"),D(".05"))
        p=ExecutionPolicy(D("3"),D("0"),timedelta(0),timedelta(seconds=10),D("1"),D("0"))
        result=replay([Quote(t,D("1.1000"),D("1.1001")),Quote(t+timedelta(seconds=1),D("1.1020"),D("1.1021"))],
            decision_time=t,direction="LONG",units=D("1000"),stop=D("1.0990"),target=D("1.1020"),
            risk_budget_usd=D("10"),policy=p,entry_gate=lambda t:True,rollover_times=(),on_mark=marks.record)
        self.assertEqual(marks.marks[0]["nav"],D("998.9"))
        self.assertEqual(marks.marks[0]["margin_used"],D("55.005"))
        self.assertEqual(marks.marks[-1]["margin_used"],D("0"))
        self.assertEqual(marks.marks[-1]["nav"],D("1000")+D(result["modeled_net_usd"]))
        self.assertFalse(marks.marks[-1]["broker_verified"])
        with self.assertRaises(ValueError):
            marks.record(dict(time=t))

class TickCsvTests(unittest.TestCase):
    def test_strict_tick_stream(self):
        from io import StringIO
        from analytics.historical_tick_csv import read_ticks
        header="time_utc,bid,ask\n"
        row="2024-01-03T12:00:00.123Z,1.1,1.1001\n"
        quotes=list(read_ticks(StringIO(header+row+row)))
        self.assertEqual(len(quotes),1)
        self.assertEqual(quotes[0].time.microsecond,123000)
        for bad in [
            "2024-01-03T12:00:00,1.1,1.1001\n",
            "2024-01-03T12:00:00+02:00,1.1,1.1001\n",
            "2024-01-03T12:00:00.123Z,1.1,1.1002\n",
            "2024-01-03T11:00:00Z,1.1,1.1001\n",
            "2024-01-03T12:00:01Z,1.2,1.1\n",
        ]:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                list(read_ticks(StringIO(header+row+bad)))
        with self.assertRaises(ValueError):
            list(read_ticks(StringIO("time,open,high,low,close\n")))
