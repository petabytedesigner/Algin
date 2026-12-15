from datetime import timedelta
from decimal import Decimal as D
from copy import deepcopy
import json
import pytest
from research.backtest.portfolio_tests.test_portfolio import T,BAR,b
from research.backtest.data_pipeline.oanda_mba import INSTRUMENTS,IngestError,iso
from research.backtest.integration_engine.inputs import Series,Dataset,mid
from research.backtest.integration_engine.signals import Router
from research.backtest.integration_engine.replay import portfolio_run,signal_only,settings
from research.backtest.integration_engine.verification import check_trade
from research.backtest.signal_engine.engine import BarTrace,DirectionTrace
from utils.time_tools import parse_utc

def row(pair,t,move="SAFE"):
    n=b(pair,t,move=move)
    return {"instrument":pair,"granularity":"M15","time":t,"complete":True,"volume":1,
            **{f"{side}_{k}":getattr(getattr(n,side),k) for side in ("bid","ask") for k in ("open","high","low","close")},
            # Native fixture MID deliberately distinct from the mean of bid/ask.
            **{f"mid_{k}":getattr(n.bid,k) for k in ("open","high","low","close")}}

def fixture(*,omit=(),move="TARGET",n=4):
    series={}
    for k in INSTRUMENTS:
        rows=[row(k,T+j*BAR,move=move if k=="EUR_USD" and j==1 else "SAFE")
              for j in range(n) if (k,j) not in omit]
        series[k]=Series(k,[row(k,T-BAR)],rows)
    return Dataset(T,T+n*BAR,series,{},"SYNTHETIC_TEST")

class TraceFixture:
    """Only router boundary tests use injected D trace; native job uses actual D."""
    def __init__(self,pair,candles):
        self.pair=pair;self.times=[parse_utc(c["time"]) for c in candles]
        self.atr=[.001]*len(candles)
    def at(self,i):
        t=self.times[i]
        if self.pair=="EUR_USD" and t>=T:
            s={"instrument":self.pair,"direction":"LONG","grade":"B","score":70.0,
               "timestamp":iso(t+BAR),"setup_id":"synthetic-setup"}
            return BarTrace(self.pair,iso(t),None,(1.,1.,.001),
                (DirectionTrace("LONG","OBSERVED","OBSERVE_ONLY",{},70.,"B",s),
                 DirectionTrace("SHORT","REJECTED","TREND_OR_RESET")),"LONG")
        return BarTrace(self.pair,iso(t),None,(1.,1.,.001),
             (DirectionTrace("LONG","REJECTED","TREND_OR_RESET"),
              DirectionTrace("SHORT","REJECTED","TREND_OR_RESET")),None)

@pytest.fixture
def known_trace(monkeypatch):
    monkeypatch.setattr("research.backtest.integration_engine.signals.FastEngine",TraceFixture)

def test_native_mid_not_inferred():
    r=row("EUR_USD",T)
    assert mid(r)["high"]==r["mid_high"]
    assert mid(r)["high"]!=(r["bid_high"]+r["ask_high"])/2

@pytest.mark.parametrize("bad",["mid","duplicate","incomplete","pair"])
def test_series_reject_invalid_native_input(bad):
    r=row("EUR_USD",T)
    if bad=="mid":r["mid_low"]=D(100)
    if bad=="incomplete":r["complete"]=False
    if bad=="pair":r["instrument"]="GBP_USD"
    with pytest.raises(IngestError):
        Series("EUR_USD",[],[r,r] if bad=="duplicate" else [r])

def test_dataset_refuses_out_of_scope_rows():
    d=fixture()
    with pytest.raises(IngestError,match="TIME_SCOPE"):
        Dataset(T,T+BAR,d.series,{},"SYNTHETIC_TEST")

def test_router_cannot_consume_current_or_missing_bar(known_trace):
    d=fixture();r=Router(d)
    with pytest.raises(IngestError,match="PRIOR_MBA_BINDING"):r(T,d.at(T))
    r=Router(d);assert r(T,{})==()
    with pytest.raises(IngestError,match="PRIOR_MBA_BINDING"):r(T+BAR,{})

def test_router_native_signal_close_and_horizon(known_trace):
    d=fixture();r=Router(d);assert r(T,{})==()
    for j in range(1,4):
        out=r(T+j*BAR,d.at(T+(j-1)*BAR))
        assert len(out)==1 and out[0].intent.decision_time==T+j*BAR
    s=r.finish()
    assert s["emitted"]==3 and s["terminal_candidates"]==1
    assert sum(x["bars"] for x in s["funnel"]["pair_year"].values())==32
    with pytest.raises(IngestError):r.finish()

def test_real_D_adapter_no_future_trace_and_prefix(tmp_path):
    d=fixture(n=60);cut=T+30*BAR
    a,_=portfolio_run(d,tmp_path/"a.jsonl",cut=cut)
    p,_=portfolio_run(d.prefix(cut),tmp_path/"p.jsonl",cut=cut)
    assert a["prefix_head"]==p["prefix_head"] and a["prefix_events"]==p["prefix_events"]
    assert a["prefix_trace_sha256"]==p["trace_sha256"]

def test_full_positive_pipeline_and_diagnostic(known_trace,tmp_path):
    d=fixture();a,r=portfolio_run(d,tmp_path/"a.jsonl",cut=T+2*BAR)
    b,_=portfolio_run(d,tmp_path/"b.jsonl",cut=T+2*BAR)
    p,_=portfolio_run(d.prefix(T+2*BAR),tmp_path/"p.jsonl",cut=T+2*BAR)
    assert a["ledger_sha256"]==b["ledger_sha256"] and a["report_sha256"]==b["report_sha256"]
    assert a["prefix_head"]==p["prefix_head"] and a["prefix_trace_sha256"]==p["trace_sha256"]
    assert a["report"]["summary"]["known"]==1 and a["report"]["summary"]["total_net_r"]==3
    assert a["spot_checks"]==1 and a["report"]["signal_funnel"]["terminal_candidates"]==1
    z=signal_only(d,r);assert z["spot_checks"]==1 and z["report"]["summary"]["total_net_r"]==3
    assert z["report"]["candidate_outcomes"]["DUPLICATE_SELECTED_SETUP"]==3
    assert z["report"]["status"]=="SIGNAL_ONLY_ENGINEERING_NOT_PORTFOLIO_NAV"

def test_missing_exact_open_no_late_first_setup_fill(known_trace,tmp_path):
    d=fixture(omit=(("EUR_USD",1),))
    a,r=portfolio_run(d,tmp_path/"a.jsonl")
    assert a["report"]["funnel_first_reason"]["ENTRY_GAP_CANCELLED"]==1
    z=signal_only(d,r)
    assert z["report"]["candidate_outcomes"]["REJECTED:ENTRY_GAP_CANCELLED"]==1
    assert z["spot_checks"]==0

def test_stop_loss_checked_from_raw(known_trace,tmp_path):
    d=fixture(move="STOP");a,r=portfolio_run(d,tmp_path/"a.jsonl")
    assert a["spot_checks"]==1 and a["report"]["summary"]["total_net_r"]==-1
    assert signal_only(d,r)["report"]["summary"]["total_net_r"]==-1

def test_exact_conversion_quote_never_forward_filled():
    d=fixture(omit=(("USD_JPY",1),))
    assert "USD_JPY" not in d.quotes(T+BAR,"OPEN")
    assert "USD_JPY" in d.quotes(T+BAR,"CLOSE")
    assert "USD_JPY" not in d.quotes(T+2*BAR,"CLOSE")

def test_risk_and_cost_for_engineering_only():
    p,c,limits,capital,home=settings()
    assert p.name=="R0_REFERENCE" and c.id=="SPREAD_ONLY_DIAGNOSTIC"
    assert capital==10000 and home=="USD"
    assert all(x.provenance=="SYNTHETIC_TEST" for x in limits.values())
