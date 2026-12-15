from copy import deepcopy
from dataclasses import replace
from datetime import datetime,timezone
from decimal import Decimal as D
import json
import sqlite3
import pytest
from research.backtest.data_pipeline.oanda_mba import INSTRUMENTS,IngestError
from research.backtest.integration_tests.test_integration import fixture,row,known_trace,T,BAR
from research.backtest.integration_engine.inputs import Dataset,Series
from research.backtest.execution_engine.models import Intent,Costs
from research.backtest.execution_engine.replay import simulate_intent
from research.backtest.portfolio_engine.rules import Profile,Limits
from research.backtest.baseline_engine.authorization import validate,configuration,SCOPE,TRIAL,STATISTICS
from research.backtest.baseline_engine.verification import verify_result
from research.backtest.baseline_engine.replay import run_portfolio,run_signal_only,public_report
from research.backtest.baseline_engine.registry import BaselineRegistry
from research.backtest.integration_engine.replay import sha

def auth():
    return {"schema_version":1,"status":"USER_APPROVED_F_DEVELOPMENT_ONLY","trial_id":TRIAL,
        "scope":deepcopy(SCOPE),"cost_scenario":"BASE_MODEL","limits_provenance":"SYNTHETIC_TEST",
        "publication":"PUBLIC_AGGREGATES_PRIVATE_EPHEMERAL","profile":"R0_REFERENCE",
        "account":{"currency":"USD","initial_capital":"10000","synthetic":True},
        "management":"FULL_SL_TP","statistics":dict(STATISTICS),"news_used":False,
        "validation_final_authorized":False}

def test_auth_missing_fails_before_run(tmp_path):
    with pytest.raises(IngestError,match="EXPLICIT_AUTH_REQUIRED"):configuration(tmp_path/"missing")

@pytest.mark.parametrize("change",["scope","profile","status","news_used","validation_final_authorized","statistics","publication"])
def test_auth_forbids_expanded_scope(change):
    a=auth()
    a[change]={"scope":{**SCOPE,"to_exclusive_utc":"2027-01-01T00:00:00+00:00"},"profile":"R1_RESEARCH",
        "status":"PENDING","news_used":True,"validation_final_authorized":True,"statistics":{},
        "publication":"PUBLIC_RAW"}[change]
    with pytest.raises(IngestError,match="AUTH_"):validate(a)

def test_explicit_synthetic_limits_and_cost_choice(tmp_path):
    a=auth();p=tmp_path/"approval.json";p.write_text(json.dumps(a))
    _,profile,cost,limits,capital,home=configuration(p)
    assert profile.name=="R0_REFERENCE" and cost.id=="BASE_MODEL" and home=="USD" and capital==10000
    assert all(x.provenance=="SYNTHETIC_TEST" for x in limits.values())

def test_current_margin_needs_receipt(tmp_path):
    a=auth();a["limits_provenance"]="CURRENT_OANDA_SNAPSHOT_HYPOTHETICAL"
    p=tmp_path/"approval.json";p.write_text(json.dumps(a))
    with pytest.raises(IngestError,match="PRIVATE_METADATA_REQUIRED"):configuration(p)

def closure(data,costs):
    p=Profile.frozen("R0_REFERENCE")
    i=Intent("EUR_USD","LONG","B","f-test",data.start,D(".001"))
    r=simulate_intent(i,iter(data.series["EUR_USD"].bars),data.end,p.entry,costs,D(1000),"USD",quote_at=data.quotes)
    assert r.status=="CLOSED_MODELED"
    assert verify_result(r.trade,data,p.entry,costs)
    return r.trade

@pytest.mark.parametrize("move",["TARGET","STOP"])
def test_full_cost_native_fill_and_commission(move):
    d=fixture(move=move);c=Costs.proposed("BASE_MODEL");r=closure(d,c)
    assert r.entry_commission_home>0 and r.exit_commission_home>0 and r.net_home<r.gross_home
    assert r.exit.exit_slippage_pips==(D(".2") if move=="STOP" else 0)
    assert r.plan.entry_slippage_pips==D(".2")
    if move=="TARGET":assert 0<r.net_r<3
    else:assert r.net_r<-1

def test_wednesday_financing_independent_reconciliation():
    t=datetime(2019,1,9,21,15,tzinfo=timezone.utc)
    data=Dataset(t,t+6*BAR,{k:Series(k,[],[row(k,t+j*BAR,"TARGET" if k=="EUR_USD" and j==3 else "SAFE")
                                                 for j in range(6)]) for k in INSTRUMENTS},{}, "SYNTHETIC_TEST")
    r=closure(data,Costs.proposed("BASE_MODEL"))
    assert len(r.rollovers)==1 and r.rollovers[0].charged_days==3 and r.financing_home>0

def test_full_cost_check_rejects_changed_net():
    d=fixture();c=Costs.proposed("BASE_MODEL");r=closure(d,c)
    with pytest.raises(IngestError,match="CHECK_NET"):
        verify_result(replace(r,net_home=r.net_home+D(1)),d,Profile.frozen("R0_REFERENCE").entry,c)

def test_full_models_public_aggregates_only(known_trace,tmp_path):
    d=fixture();p=Profile.frozen("R0_REFERENCE");c=Costs.proposed("BASE_MODEL")
    stats={"seed":187,"draws":100,"confidence":.95}
    a,r=run_portfolio(d,tmp_path,p,c,{k:Limits.synthetic(k) for k in INSTRUMENTS},D(10000),"USD",stats)
    b=run_signal_only(d,tmp_path,r,p,c,"USD",stats)
    public=public_report(a,b)
    assert public["R0_PORTFOLIO"]["summary"]["known"]==1 and public["SIGNAL_ONLY"]["summary"]["known"]==1
    assert "episodes" not in public["R0_PORTFOLIO"]["portfolio_drawdown"]
    assert "final_nav" not in public["SIGNAL_ONLY"]
    assert public["R0_PORTFOLIO"]["summary"]["expectancy_r"]==pytest.approx(b["summary"]["expectancy_r"])
    json.dumps(public,allow_nan=False)
    a["summary"]["setup_id"]="private"
    with pytest.raises(IngestError,match="PUBLIC_PRIVATE_FIELD"):public_report(a,b)

def registration():
    a=auth()
    return {"trial_id":TRIAL,"authorization":a,"authorization_sha256":sha(a),"code_sha":"a"*40,
            "data_commit":"b"*40,"input_signatures_sha256":"c"*64,"environment_sha256":"d"*64,
            "hypothesis":"MEASURE_FROZEN_V1_R0_AND_SIGNAL_ONLY_WITHOUT_TUNING","workflow_run_id":"123","run_attempt":"1"}

def test_historical_registry_narrow_and_append_only(tmp_path):
    r=BaselineRegistry(tmp_path/"trial.db")
    m=registration();r.register(m)
    with pytest.raises(IngestError,match="ALREADY_REGISTERED"):r.register(m)
    r.finish(TRIAL,"FAILED",evidence_sha256="e"*64,note="synthetic verification")
    a=r.audit(expected_count=2)
    assert a["historical_trials"]==1 and a["outcomes"]=={"FAILED":1}
    with pytest.raises(sqlite3.IntegrityError,match="APPEND_ONLY"):r.db.execute("DELETE FROM journal")
    r.close()

def test_historical_registry_rejects_wrong_authorization(tmp_path):
    r=BaselineRegistry(tmp_path/"trial.db");m=registration()
    m["authorization"]["validation_final_authorized"]=True;m["authorization_sha256"]=sha(m["authorization"])
    with pytest.raises(IngestError):r.register(m)
    assert r.audit()["historical_trials"]==0;r.close()
