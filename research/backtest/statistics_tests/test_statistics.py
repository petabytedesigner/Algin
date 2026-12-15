from copy import deepcopy
from datetime import timedelta
from decimal import Decimal
import json
import sqlite3
import pandas as pd
import pytest
from research.backtest.portfolio_tests.test_portfolio import T,BAR,seeded,bars,admission,c
from research.backtest.data_pipeline.oanda_mba import INSTRUMENTS,IngestError
from research.backtest.statistics_engine.metrics import frame,summarize,breakdown,drawdown,portfolio_report,streak
from research.backtest.statistics_engine.inference import infer,compare,overlapping_clusters,r_path_stats,calendar_blocks
from research.backtest.statistics_engine.experiments import Registry
from research.backtest.statistics_engine.funnel import SignalFunnel
from research.backtest.statistics_engine.assessment import review
from research.backtest.signal_engine.engine import BarTrace,DirectionTrace

def fixture():
    z,pre=seeded()
    now=bars(T,alter={"EUR_USD":{"move":"TARGET"},"GBP_USD":{"move":"STOP"}})
    admission(z,T,pre,now,[c("EUR_USD",grade="A"),c("GBP_USD",grade="B")])
    out=z.finish(T+BAR,now)
    return z,out

def wires(z):
    return [r["data"]["result"] for r in z.ledger.records if r["kind"]=="TRADE_CLOSED_MODELED"]

def report(z,out):
    return portfolio_report(iter(z.ledger.records),expected_head=out.ledger_sha256,
            expected_count=out.ledger_events,years=[2019],pairs=INSTRUMENTS)

def test_hand_calculated_R_and_pf_with_actual_execution_ledger():
    z,out=fixture();rep,df=report(z,out);s=rep["summary"]
    assert df["net_r"].tolist()==[3,-1]
    assert s["total_net_r"]==2 and s["expectancy_r"]==1 and s["net_pf"]["value"]==3
    assert s["win_rate"]==.5 and s["wins"]==s["losses"]==1 and s["explicit_cost_r"]["mean"]==0
    assert s["duration_min_lower"]["mean"]==0 and s["duration_min_upper"]["mean"]==15
    assert rep["final_balance"]==float(out.snapshot.balance) and rep["final_nav"]==float(out.snapshot.nav)
    assert rep["trade_counts"]["modeled_entries"]==2 and rep["trade_counts"]["closed"]==2
    assert rep["status"]=="CLOSED_MODEL_DESCRIPTIVE_ONLY"
    assert rep["portfolio_drawdown"]["max_observed_drawdown_pct"]==pytest.approx(float(out.max_observed_drawdown_pct))
    assert rep["max_observed_reservations_and_margin"]["reserved_slots"]==2
    assert rep["funnel_first_reason"]==out.funnel and rep["sizing_limiters"]==out.sizing_limiters
    json.dumps(rep,allow_nan=False)

def test_breakdowns_keep_every_declared_pair_year_and_zero_counts():
    z,out=fixture();df=frame(wires(z));s=breakdown(df,years=[2019,2020],pairs=INSTRUMENTS)
    assert len(s["month"])==24 and len(s["hour_utc"])==24 and len(s["pair"])==8
    assert s["pair"]["EUR_USD"]["expectancy_r"]==3 and s["pair"]["GBP_USD"]["expectancy_r"]==-1
    assert s["year"]["2020"]["known"]==0 and s["year"]["2020"]["expectancy_r"] is None
    assert s["grade"]["A"]["known"]==1 and s["grade"]["B"]["known"]==1
    assert s["hour_utc"]["10"]["closed"]==2

def test_unknown_path_is_not_a_known_win_even_with_money_estimate():
    z,_=fixture();r=deepcopy(wires(z)[0]);r["gap_path_unknown"]=True;r["keep_risk_reservation"]=True
    df=frame([r]);s=summarize(df)
    assert s["closed"]==1 and s["known"]==0 and s["unknown"]==1
    assert s["expectancy_r"] is None and s["net_pf"]["status"]=="UNDEFINED"

def test_unknown_monetary_net_not_zero():
    z,_=fixture();r=deepcopy(wires(z)[0])
    for k in ("gross_home","gross_r","net_home","net_r"):r[k]=None
    r["monetary_valuation_known"]=False;r["keep_risk_reservation"]=True
    assert summarize(frame([r]))["unknown"]==1

@pytest.mark.parametrize("field,value",[("net_r","99"),("planned_risk_home","0"),("quantity","1"),("entry_commission_home","-1")])
def test_reject_inconsistent_ledger_trade(field,value):
    z,_=fixture();r=deepcopy(wires(z)[0]);r[field]=value
    with pytest.raises(IngestError,match="STATISTICS_"):frame([r])

def test_duplicate_trade_rejected():
    z,_=fixture();r=wires(z)[0]
    with pytest.raises(IngestError,match="DUPLICATE_TRADE"):frame([r,r])

def test_pf_no_losses_and_empty_are_not_infinite_json():
    z,_=fixture();win=summarize(frame(wires(z)[:1]));empty=summarize(frame([]))
    assert win["net_pf"]=={"value":None,"status":"NO_LOSSES"}
    assert empty["total_net_r"] is None and empty["win_rate"] is None
    json.dumps({"win":win,"empty":empty},allow_nan=False)

def test_corrupt_ledger_or_truncation_fails():
    z,out=fixture();rows=deepcopy(z.ledger.records);rows[0]["data"]["initial_capital"]="1"
    for data in (rows,z.ledger.records[:-1]):
        with pytest.raises(IngestError):
            portfolio_report(data,expected_head=out.ledger_sha256,expected_count=out.ledger_events,years=[2019],pairs=INSTRUMENTS)

def test_wrong_external_ledger_anchor_fails():
    z,out=fixture()
    with pytest.raises(IngestError,match="LEDGER_ANCHOR"):
        portfolio_report(z.ledger.records,expected_head="0"*64,expected_count=out.ledger_events,years=[2019],pairs=INSTRUMENTS)

def test_open_horizon_is_not_closed_or_liquidated():
    z,pre=seeded();now=bars(T);admission(z,T,pre,now,[c("EUR_USD")]);out=z.finish(T+BAR,now)
    rep,df=report(z,out)
    assert rep["status"]=="INCOMPLETE_MODEL" and len(df)==0 and rep["trade_counts"]["open_unresolved"]==1
    assert rep["summary"]["expectancy_r"] is None

def test_drawdown_recovery_and_censoring():
    times=[T+BAR*i for i in range(7)]
    dd=drawdown(zip(times,[100,90,80,100,None,85,90]))
    assert dd["max_observed_drawdown_pct"]==20 and dd["unknown_observations"]==1
    assert dd["maximum_observed_recovery_seconds"]==45*60
    assert dd["episodes"][0]["recovered"] and not dd["episodes"][0]["crosses_unknown"]
    assert not dd["episodes"][1]["recovered"] and dd["episodes"][1]["crosses_unknown"]
    assert not dd["complete_sampled_path"]

def test_fixed_R_drawdown_no_artificial_compound_nav():
    assert r_path_stats([3,-1,-2,3,-1])==(3,2,2)

def test_streak_breaks_unknown():
    df=pd.DataFrame({"known":[True,True,False,True,True,True],"net_r":[-1,-1,None,-1,-1,2]})
    assert streak(df)=={"longest_observed_losses":2,"unknown_breaks":1}

def sample(values=(1.,-1.,2.,3.)):
    return pd.DataFrame([{"entry":T+timedelta(weeks=j),"recognized":T+timedelta(weeks=j,minutes=15),
                          "known":True,"net_r":x} for j,x in enumerate(values)])

def opts():
    return dict(seed=123,draws=400,confidence=.95)

def test_bootstrap_and_block_permutation_reproducible():
    df=sample();end=T+timedelta(weeks=4);a=infer(df,T,end,**opts());b=infer(df,T,end,**opts())
    assert a==b and a["nonempty_blocks"]==4 and a["holding_interval_clusters"]==4
    assert a["bootstrap"]["expectancy_r_ci"][0]<=1.25<=a["bootstrap"]["expectancy_r_ci"][1]
    assert a["monte_carlo"]["unit"]=="R_NOT_NAV_PERCENT" and a["monte_carlo"]["max_simulated_drawdown_r"]==1
    assert not a["independence_verified"] and not a["nav_monte_carlo"]

def test_overlap_cross_week_connects_blocks_and_clusters():
    df=sample();df.loc[0,"recognized"]=df.loc[1,"recognized"]
    blocks,(values,)=calendar_blocks([df],T,T+timedelta(weeks=4))
    assert overlapping_clusters(df)==3 and len(values[0])==2
    assert sum(len(v) for v in values)==4

def test_one_cluster_insufficient():
    df=sample();df["entry"]=T;df["recognized"]=T+BAR
    assert infer(df,T,T+BAR,**opts())["status"]=="INSUFFICIENT_BLOCKS"

def test_scope_exclusive_and_unknown():
    df=sample();end=T+timedelta(weeks=3)
    with pytest.raises(IngestError,match="RESAMPLE_TRADE_SCOPE"):infer(df,T,end,**opts())
    df.loc[0,"known"]=False
    assert infer(df,T,T+timedelta(weeks=4),**opts())["unknown_closed"]==1

@pytest.mark.parametrize("delta,expected",[(.5,"IMPROVEMENT"),(-.5,"DEGRADATION"),(0,"NEUTRAL")])
def test_paired_calendar_compare(delta,expected):
    base=sample();var=base.copy();var["net_r"]+=delta
    r=compare(base,var,T,T+timedelta(weeks=4),**opts(),equivalence_r=.1,min_nonempty_blocks=3)
    assert r["decision"]==expected and r["delta_expectancy_r"]==pytest.approx(delta)
    assert r["delta_ci"]==pytest.approx([delta,delta])

def test_comparison_unknown_is_insufficient():
    base=sample();var=base.copy();var.loc[0,"known"]=False
    assert compare(base,var,T,T+timedelta(weeks=4),**opts(),equivalence_r=.1,min_nonempty_blocks=3)["decision"]=="INSUFFICIENT_EVIDENCE"

def trial(t="base"):
    return dict(trial_id=t,mode="SYNTHETIC_ENGINEERING",split="SYNTHETIC",kind="BASELINE",
                hypothesis="Known synthetic exercise",base_trial=None,code_sha="a"*40,data_sha256="b"*64,
                environment_sha256="c"*64,protocol_sha256="d"*64,parameters={"x":1,"y":2},
                scope={"from_utc":T.isoformat(),"to_exclusive_utc":(T+BAR).isoformat(),"pairs":["EUR_USD"],"granularity":"M15"},
                statistics={**opts(),"equivalence_r":.1,"min_nonempty_blocks":3})

def test_journal_requires_registration_tracks_failed_and_aborted(tmp_path):
    db=Registry(tmp_path/"journal.db")
    with pytest.raises(IngestError,match="UNREGISTERED"):db.finish("base","FAILED",evidence_sha256="e"*64,note="failure")
    for t,outcome in [("base","COMPLETED"),("fail","FAILED"),("abort","ABORTED")]:
        db.register(trial(t));db.finish(t,outcome,evidence_sha256="e"*64,note="synthetic")
    db.register(trial("pending"));a=db.audit()
    assert a["registered_trials"]==4 and a["outcomes"]=={"COMPLETED":1,"FAILED":1,"ABORTED":1,"REGISTERED":1}
    assert db.audit(expected_head=a["sha256"],expected_count=7)==a
    with pytest.raises(IngestError,match="TERMINAL"):db.finish("base","COMPLETED",evidence_sha256="e"*64,note="again")
    with pytest.raises(sqlite3.IntegrityError,match="APPEND_ONLY"):db.db.execute("DELETE FROM journal")
    db.close()

def test_journal_one_factor_scope_and_holdout_lock(tmp_path):
    db=Registry(tmp_path/"journal.db");db.register(trial());db.finish("base","COMPLETED",evidence_sha256="a"*64,note="done")
    m=trial("variant");m.update(kind="SINGLE_FACTOR",base_trial="base",parameters={"x":2,"y":3})
    with pytest.raises(IngestError,match="NOT_SINGLE_FACTOR"):db.register(m)
    m["parameters"]["y"]=2;m["data_sha256"]="1"*64
    with pytest.raises(IngestError,match="NONCOMPARABLE"):db.register(m)
    m["data_sha256"]="b"*64;db.register(m)
    m=trial("holdout");m["split"]="FINAL"
    with pytest.raises(IngestError,match="NOT_AUTHORIZED"):db.register(m)
    assert db.audit()["historical_trials"]==0
    db.close()

def test_journal_external_anchor_mismatch(tmp_path):
    db=Registry(tmp_path/"journal.db");db.register(trial())
    with pytest.raises(IngestError,match="REGISTRY_ANCHOR"):db.audit(expected_count=2)
    db.close()

def test_signal_funnel_two_directions_and_duplicate_setup():
    f=SignalFunnel()
    for j in range(2):
        f.record(BarTrace("EUR_USD",(T+j*BAR).isoformat(),None,(1.,1.,1.),
              (DirectionTrace("LONG","OBSERVED","OBSERVE_ONLY",{},70.,"B",{"setup_id":"s"}),
               DirectionTrace("SHORT","REJECTED","TREND_OR_RESET")),"LONG"))
    r=f.report();s=r["pair_year"]["EUR_USD:2019"]
    assert s["bars"]==2 and s["direction_records"]==4 and s["selected_signals"]==2
    assert s["duplicate_selected"]==1 and r["unique_selected_setups"]==1
    assert s["SHORT"]["TREND_OR_RESET"]==2

def test_review_never_certifies_point_targets():
    z,out=fixture();rep,df=report(z,out);inf=infer(df,T,T+BAR,**opts())
    result=review(rep,inf,min_year_trades=1,min_pair_trades=1,max_drawdown_pct=10)
    assert not result["performance_acceptance"] and result["criteria"]["known_trades"]=="MISSED_POINT_TARGET"
    assert result["criteria"]["positive_pairs"]["status"]=="INSUFFICIENT_SUPPORT"
    assert result["criteria"]["independent_final"]=="NOT_AUTHORIZED"
