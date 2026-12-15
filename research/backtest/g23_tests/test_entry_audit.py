"""G2/G3 tests use synthetic quotes only, never broker data."""
from dataclasses import asdict
from datetime import datetime,timedelta,timezone
from decimal import Decimal as D
import pytest
from research.backtest.g23_entry_audit import BASE,G2,G3,REL,candidate_policy,stop_distance_pips,protocol_check
from research.backtest.execution_engine.models import Intent,EntryPolicy,Costs,BAR,spec
from research.backtest.execution_engine.fills import prepare_entry
from research.backtest.data_pipeline.fx_conversion import Quote

def test_predeclared_two_independent_trials():
    f,p=protocol_check()
    assert [t["id"] for t in p["trials"]]==[G2,G3]
    assert p["g1_not_adopted"] and not p["validation_final_authorized"]

@pytest.mark.parametrize("pair,atr,bid",[("EUR_USD","0.000333","1.10000"),("USD_JPY","0.0333","110.000")])
@pytest.mark.parametrize("direction",["LONG","SHORT"])
def test_relative_cap_uses_tick_rounded_stop_risk(pair,atr,bid,direction):
    t=datetime(2019,1,2,10,tzinfo=timezone.utc)
    i=Intent(pair,direction,"B","synthetic",t-BAR,D(atr))
    p=EntryPolicy();s=spec(pair);costs=Costs.proposed("BASE_MODEL")
    assert stop_distance_pips(i,p)==D("5")
    v=candidate_policy(G2,i,p)
    assert v.max_spread_pips==D(".6")
    assert {k for k in asdict(p) if asdict(p)[k]!=asdict(v)[k]}=={"max_spread_pips"}
    b=D(bid);a=b+D(".6")*s.pip
    q=Quote(pair,t,"OPEN",b,a)
    accepted=prepare_entry(i,t,q,v,costs)
    assert accepted.status=="READY"
    assert accepted.plan.planned_risk_per_unit/s.pip==D("5")
    rejected=prepare_entry(i,t,Quote(pair,t,"OPEN",b,a+s.tick),v,costs)
    assert rejected.reason=="ENTRY_SPREAD_LIMIT"

def test_session_off_preserves_spread_and_fx_week():
    t=datetime(2019,1,2,22,tzinfo=timezone.utc)
    i=Intent("EUR_USD","LONG","B","synthetic",t-BAR,D(".0004"))
    p=EntryPolicy();costs=Costs.proposed("BASE_MODEL")
    v=candidate_policy(G3,i,p)
    assert {k for k in asdict(p) if asdict(p)[k]!=asdict(v)[k]}=={"sessions_enabled"}
    q=Quote(i.pair,t,"OPEN",D("1.10000"),D("1.10020"))
    assert prepare_entry(i,t,q,p,costs).reason=="ENTRY_SESSION_CLOSED"
    assert prepare_entry(i,t,q,v,costs).status=="READY"
    assert prepare_entry(i,t,Quote(i.pair,t,"OPEN",D("1.10000"),D("1.10026")),v,costs).reason=="ENTRY_SPREAD_LIMIT"
    sat=datetime(2019,1,5,12,tzinfo=timezone.utc)
    j=Intent(i.pair,i.direction,i.grade,"weekend",sat-BAR,i.atr)
    assert prepare_entry(j,sat,Quote(j.pair,sat,"OPEN",q.bid,q.ask),v,costs).reason=="ENTRY_NOMINAL_WEEK_CLOSED"
    assert candidate_policy(BASE,i,p)==p
