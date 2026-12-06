import unittest
from datetime import datetime, timezone, timedelta
from decimal import Decimal as D
from types import SimpleNamespace
from dataclasses import replace
from risk.trade_plan import AccountFunds, InstrumentRules, ExposureBook, ExposureReservation, LossState, RiskPolicy
from analytics.historical_quote_execution import Quote, ExecutionPolicy
from analytics.historical_planned_execution import replay_planned

class PlannedExecutionTests(unittest.TestCase):
    def run_case(self, **kwargs):
        t=kwargs.pop("t",datetime(2024,1,3,12,tzinfo=timezone.utc))
        s=SimpleNamespace(timestamp=t,instrument="EUR_USD",direction="LONG",grade="A",score=90)
        a=AccountFunds("sim","USD",D("10000"),D("10000"),D("10000"),D("0"),0,0,"sim")
        rules=InstrumentRules("EUR_USD","CURRENCY",-4,5,0,D("1"),D("1000000"),D("0"),D("0.05"))
        p=ExecutionPolicy(D("2.5"),D("1"),timedelta(seconds=1),timedelta(seconds=10),D("1"),D("0"))
        q=[Quote(t+timedelta(seconds=1),D("1.1000"),D("1.1001")),Quote(t+timedelta(seconds=2),D("1.1050"),D("1.1051"))]
        args=dict(decision_time=t,signal=s,atr=D("0.001"),account=a,instrument=rules,exposure=ExposureBook("sim",(),True,True),losses=LossState(D("10000"),0,True,day_start_nav=D("10000"),daily_realized_loss_home=D("0")),execution_policy=p,calendar=SimpleNamespace(evaluate_entry=lambda *a,**k: {"hypothetical_entry_allowed":True}),risk_policy=RiskPolicy(),require_session=True,rollover_times=(),snapshot_time=q[0].time)
        args.update(kwargs)
        return replay_planned(q,**args)
    def test_real_planner_modeled_fill(self):
        result=self.run_case()
        self.assertEqual(result["status"],"RESOLVED_MODELED_EXECUTION")
        self.assertLessEqual(D(result["trace"][0]["nominal_risk_usd"]),D("100"))
        self.assertFalse(result["broker_verified"])
    def test_weekend_even_without_sessions(self):
        self.assertEqual(self.run_case(t=datetime(2024,1,6,12,tzinfo=timezone.utc),require_session=False)["status"],"NO_ENTRY_SESSION")
    def test_unknown_exposure(self):
        self.assertEqual(self.run_case(exposure=ExposureBook("sim"))["status"],"NO_ENTRY_RISK_POLICY")
    def test_news(self):
        self.assertEqual(self.run_case(calendar=SimpleNamespace(evaluate_entry=lambda *a,**k: {"hypothetical_entry_allowed":False}))["status"],"NO_ENTRY_NEWS")
    def test_stale_snapshot(self):
        self.assertEqual(self.run_case(snapshot_time=datetime(2024,1,3,12,tzinfo=timezone.utc))["status"],"NO_ENTRY_SNAPSHOT_TIME_MISMATCH")
    def test_loss_lock(self):
        self.assertEqual(self.run_case(losses=LossState(D("10000"),3,True,day_start_nav=D("10000"),daily_realized_loss_home=D("0")))["status"],"NO_ENTRY_RISK_POLICY")

class SequenceTests(unittest.TestCase):
    def test_competing_signals_and_balance(self):
        from analytics.historical_sequence import replay_sequence
        t=datetime(2024,1,3,12,tzinfo=timezone.utc)
        def signal(seconds):
            return SimpleNamespace(timestamp=t+timedelta(seconds=seconds),instrument="EUR_USD",direction="LONG",grade="A",score=90)
        rules=InstrumentRules("EUR_USD","CURRENCY",-4,5,0,D("1"),D("1000000"),D("0"),D(".05"))
        p=ExecutionPolicy(D("2.5"),D("1"),timedelta(seconds=1),timedelta(seconds=10),D("1"),D("0"))
        q=[Quote(t+timedelta(seconds=n),D(b),D(a)) for n,b,a in [(1,"1.1000","1.1001"),(2,"1.1050","1.1051"),(4,"1.1000","1.1001"),(5,"1.1050","1.1051")]]
        result=replay_sequence([(str(n),signal(n),D(".001"),None) for n in (0,1,3)],q,
            starting_balance=D("10000"),instrument=rules,execution_policy=p,
            calendar=SimpleNamespace(evaluate_entry=lambda *a,**k:{"hypothetical_entry_allowed":True}),
            risk_policy=RiskPolicy(),require_session=True,rollover_times=(),loss_cooldown=timedelta(minutes=10))
        a,b,c=result["results"]
        self.assertEqual(a["status"],"RESOLVED_MODELED_EXECUTION")
        self.assertEqual(b["status"],"NO_ENTRY_POSITION_OR_PENDING")
        self.assertEqual(c["status"],"RESOLVED_MODELED_EXECUTION")
        self.assertEqual(c["balance_before"],a["balance_after"])
        self.assertGreater(result["balance"],D("10000"))
        self.assertFalse(result["broker_verified"])

    def test_overnight_causal_nav(self):
        from analytics.historical_sequence import replay_sequence
        t=datetime(2024,1,3,23,59,58,tzinfo=timezone.utc)
        def signal(seconds):
            return SimpleNamespace(timestamp=t+timedelta(seconds=seconds),instrument="EUR_USD",direction="LONG",grade="A",score=90)
        rules=InstrumentRules("EUR_USD","CURRENCY",-4,5,0,D("1"),D("1000000"),D("0"),D(".05"))
        p=ExecutionPolicy(D("2.5"),D("1"),timedelta(seconds=1),timedelta(seconds=10),D("1"),D("0"))
        q=[Quote(t+timedelta(seconds=n),D(b),D(a)) for n,b,a in [(1,"1.1000","1.1001"),(2,"1.1050","1.1051"),(4,"1.1000","1.1001"),(5,"1.1050","1.1051")]]
        result=replay_sequence([(str(n),signal(n),D(".001"),None) for n in (0,1,3)],q,
            starting_balance=D("10000"),instrument=rules,execution_policy=p,
            calendar=SimpleNamespace(evaluate_entry=lambda *a,**k:{"hypothetical_entry_allowed":True}),
            risk_policy=RiskPolicy(),require_session=False,rollover_times=(),loss_cooldown=timedelta(minutes=10))
        a,b,c=result["results"]
        self.assertEqual(a["status"],"RESOLVED_MODELED_EXECUTION")
        self.assertEqual(b["status"],"NO_ENTRY_POSITION_OR_PENDING")
        self.assertEqual(c["status"],"RESOLVED_MODELED_EXECUTION")
        self.assertEqual(c["balance_before"],a["balance_after"])
        self.assertGreater(result["balance"],D("10000"))
        self.assertFalse(result["broker_verified"])
        self.assertEqual(a["day_start_source"],"LAST_CAUSAL_NAV")
        self.assertLess(a["day_start_nav"],D("10000"))
        self.assertFalse(result["blocked"])
