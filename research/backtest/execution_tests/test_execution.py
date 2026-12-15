from datetime import datetime,timedelta,timezone
from decimal import Decimal as D
from dataclasses import replace
import pytest
from research.backtest.execution_engine.models import BAR,Bar,OHLC,Intent,EntryPolicy,Costs,gap_between
from research.backtest.execution_engine.fills import prepare_entry,open_exit,intrabar_exit,SetupJournal
from research.backtest.execution_engine.lifecycle import Trade
from research.backtest.execution_engine.replay import simulate_intent
from research.backtest.data_pipeline.fx_conversion import Quote
from research.backtest.data_pipeline.oanda_mba import IngestError

T=datetime(2019,1,7,10,tzinfo=timezone.utc)
POL=EntryPolicy()
ZERO=Costs("SYNTHETIC_ZERO_FEES",".2",".2",0,0,1,0)
FEES=Costs("SYNTHETIC_FEE",".2",".2","3.5",0,1,0)
SPREAD_ONLY=Costs.proposed("SPREAD_ONLY_DIAGNOSTIC")

def q(pair,t,bid,ask,phase="OPEN"):
    return Quote(pair,t,phase,D(bid),D(ask))

def candle(t=T,bid=("1.10000","1.10040","1.09990","1.10010"),
           ask=("1.10020","1.10060","1.10010","1.10030"),pair="EUR_USD"):
    return Bar(pair,t,OHLC(*map(D,bid)),OHLC(*map(D,ask)))

def intent(direction="LONG",pair="EUR_USD",t=T,atr=".0004",key="setup-1"):
    return Intent(pair,direction,"B",key,t-BAR,D(atr))

def plan(i=None,b=None,costs=ZERO,policy=POL):
    i=i or intent();b=b or candle()
    entry=prepare_entry(i,b.time,b.opening(),policy,costs)
    assert entry.status=="READY",entry
    return entry.plan

def start(i=None,b=None,costs=ZERO,policy=POL,qty="100000",home="USD",extra=None,journal=None):
    b=b or candle();p=plan(i,b,costs,policy)
    quotes={b.pair:b.opening(),**(extra or {})}
    return Trade(p,D(qty),home,quotes,journal or SetupJournal()),quotes

def stopbar(t=T):
    return candle(t,("1.10000","1.10040","1.09950","1.10010"),
                    ("1.10020","1.10060","1.09970","1.10030"))

def targetbar(t=T):
    return candle(t,("1.10000","1.10210","1.09990","1.10010"),
                    ("1.10020","1.10230","1.10010","1.10030"))

def test_long_stop_hand_net_and_fixed_planned_R():
    b=stopbar()
    trade,quotes=start(b=b,costs=FEES)
    p=trade.plan
    assert (p.entry_reference,p.entry_fill,p.stop,p.target)==tuple(map(D,("1.10020","1.10022","1.09960","1.10200")))
    r=trade.on_close(b,quotes)
    assert r.exit.fill==D("1.09958") and r.gross_quote==D("-64")
    assert r.planned_risk_home==D("60") and r.gross_r==D("-64")/60
    assert r.entry_commission_home==r.exit_commission_home==D("3.8507")
    assert r.net_home==D("-71.7014") and r.net_r==D("-71.7014")/60
    assert r.exit.recognized_at==T+BAR and r.exit_conversion_time==T
    assert r.monetary_valuation_known and not r.keep_risk_reservation
    assert r.mae_known_quote_per_unit==D(".00062")
    assert r.mae_possible_quote_per_unit==D(".00072")
    with pytest.raises(IngestError,match="TERMINAL"):trade.on_close(b,quotes)

def test_long_target_not_double_charged_spread_or_slip():
    b=targetbar();trade,quotes=start(b=b,costs=ZERO)
    r=trade.on_close(b,quotes)
    assert r.exit.reason=="TARGET_INTRABAR" and r.exit.fill==D("1.10200")
    assert r.exit.exit_slippage_pips==0
    assert r.gross_quote==r.net_home==D("178") and r.net_r==D("178")/60
    assert r.mfe_known_quote_per_unit==D(".00178") and r.mfe_possible_quote_per_unit==D(".00188")

@pytest.mark.parametrize("direction",["LONG","SHORT"])
def test_same_bar_sl_tp_stop_first(direction):
    if direction=="LONG":
        b=candle(bid=("1.10000","1.10220","1.09950","1.10010"),
                 ask=("1.10020","1.10240","1.09970","1.10030"))
    else:
        b=candle(bid=("1.10000","1.10050","1.09790","1.10010"),
                 ask=("1.10020","1.10070","1.09810","1.10030"))
    trade,quotes=start(i=intent(direction),b=b)
    r=trade.on_close(b,quotes)
    assert r.exit.both_levels_touched and r.exit.reason=="STOP_AND_TARGET_STOP_FIRST"
    assert r.gross_quote==D("-64") and r.net_r==D("-64")/60

def test_short_target_exact_bid_entry_ask_exit():
    b=candle(bid=("1.10000","1.10030","1.09790","1.10010"),
             ask=("1.10020","1.10050","1.09810","1.10030"))
    trade,quotes=start(i=intent("SHORT"),b=b)
    r=trade.on_close(b,quotes)
    assert (trade.plan.entry_fill,trade.plan.stop,trade.plan.target)==tuple(map(D,("1.09998","1.10060","1.09820")))
    assert r.exit.fill==D("1.09820") and r.gross_quote==D("178")

def test_target_wrong_side_not_triggered_and_stop_correct_side():
    b=candle(bid=("1.10000","1.10190","1.09990","1.10010"),
             ask=("1.10020","1.10210","1.10010","1.10030"))
    assert intrabar_exit(plan(b=b),b) is None
    short=candle(bid=("1.10000","1.10050","1.09810","1.10000"),
                 ask=("1.10020","1.10070","1.09830","1.10020"))
    e=intrabar_exit(plan(intent("SHORT"),short),short)
    assert e.reason=="STOP_INTRABAR" and e.fill==D("1.10062")
    long=stopbar()
    assert intrabar_exit(plan(b=long),long).reason=="STOP_INTRABAR"

@pytest.mark.parametrize("direction,expected",[("LONG",D("1.09878")),("SHORT",D("1.10152"))])
def test_adverse_gap_open_beyond_stop(direction,expected):
    b=candle(ask=("1.10020","1.10050","1.10010","1.10030"));trade,quotes=start(i=intent(direction),b=b)
    assert trade.on_close(b,quotes) is None
    t=T+3*BAR
    quote=q("EUR_USD",t,"1.09880","1.09900") if direction=="LONG" else q("EUR_USD",t,"1.10130","1.10150")
    r=trade.on_open(quote,{quote.instrument:quote},source_confirmed_gap=True)
    assert r.exit.reason=="STOP_GAP_OPEN" and r.exit.fill==expected
    assert r.net_r < -1 and r.exit.recognized_at==t
    assert r.gap_path_unknown and r.keep_risk_reservation
    assert r.gap_exposures[0].nominal_open_slots==2
    assert r.gap_exposures[0].classification=="SOURCE_CONFIRMED_NOMINAL_OPEN_ABSENCE"
    assert r.mae_possible_quote_per_unit is None

def test_open_target_before_later_intrabar_stop_no_gap_bonus():
    b=candle();trade,quotes=start(b=b);trade.on_close(b,quotes)
    t=T+2*BAR
    nxt=candle(t,("1.10300","1.10310","1.09900","1.10000"),
                ("1.10320","1.10330","1.09920","1.10020"))
    r=trade.on_open(nxt.opening(),{"EUR_USD":nxt.opening()})
    assert r.exit.reason=="TARGET_GAP_OPEN" and r.exit.fill==D("1.10200")
    with pytest.raises(IngestError,match="TERMINAL"):
        trade.on_close(nxt,{"EUR_USD":nxt.opening()})

def test_exact_entry_ttl_spread_bound_delay_and_session():
    b=candle();i=intent()
    assert prepare_entry(i,T-BAR,b.opening(),POL,ZERO).status=="NOT_DUE"
    assert prepare_entry(i,T,None,POL,ZERO).reason=="ENTRY_GAP_CANCELLED"
    assert prepare_entry(i,T+BAR,q("EUR_USD",T+BAR,"1.1","1.1002"),POL,ZERO).reason=="ENTRY_GAP_CANCELLED"
    assert prepare_entry(i,T,q("EUR_USD",T,"1.1","1.1003"),POL,ZERO).reason=="ENTRY_SPREAD_LIMIT"
    assert prepare_entry(i,T,b.opening(),POL,replace(ZERO,entry_slip=D("2.1"))).reason=="ENTRY_PRICE_BOUND"
    delay=replace(ZERO,delay_bars=1)
    assert prepare_entry(i,T,b.opening(),POL,delay).status=="NOT_DUE"
    assert prepare_entry(i,T+BAR,candle(T+BAR).opening(),POL,delay).status=="READY"
    assert prepare_entry(i,T+BAR,candle(T+BAR).opening(),replace(POL,signal_max_age_minutes=10),delay).reason=="ENTRY_SIGNAL_EXPIRED"
    saturday=datetime(2019,1,5,10,tzinfo=timezone.utc)
    assert prepare_entry(intent(t=saturday),saturday,candle(saturday).opening(),POL,ZERO).reason=="ENTRY_NOMINAL_WEEK_CLOSED"

def test_pip_rounding_jpy_and_quote_currency_conversion():
    b=candle(bid=("150.000","150.030","149.950","150.010"),
             ask=("150.020","150.050","149.970","150.030"),pair="USD_JPY")
    trade,quotes=start(i=intent(pair="USD_JPY",atr=".04"),b=b,qty="10000")
    p=trade.plan
    assert (p.entry_fill,p.stop,p.target)==tuple(map(D,("150.022","149.960","150.200")))
    r=trade.on_close(b,quotes)
    assert r.exit.fill==D("149.958") and r.gross_quote==D("-640")
    assert r.planned_risk_quote==D("600")
    assert r.gross_home==D("-640")*(D(1)/D("150.000"))
    assert r.planned_risk_home==D("600")*(D(1)/D("150.000"))

def test_cross_missing_conversion_blocks_entry_then_unknown_exit_reserves():
    b=candle(bid=("160.000","160.030","159.980","160.010"),
             ask=("160.020","160.050","160.000","160.030"),pair="EUR_JPY")
    p=plan(intent(pair="EUR_JPY",atr=".04"),b)
    j=SetupJournal()
    with pytest.raises(IngestError,match="MISSING_EXACT_CONVERSION_QUOTE"):
        Trade(p,"10000","USD",{"EUR_JPY":b.opening()},j)
    assert j.states=={}
    extra={"EUR_USD":q("EUR_USD",T,"1.1","1.1002"),"USD_JPY":q("USD_JPY",T,"150","150.020")}
    trade,quotes=start(i=intent(pair="EUR_JPY",atr=".04"),b=b,qty="10000",extra=extra,journal=j)
    trade.on_close(b,quotes)
    t=T+BAR
    nxt=candle(t,("160.000","160.030","159.950","160.010"),
                 ("160.020","160.050","159.970","160.030"),pair="EUR_JPY")
    # Only own quote is supplied, other conversion legs are absent.
    own={"EUR_JPY":nxt.opening()}
    assert trade.on_open(nxt.opening(),own) is None
    r=trade.on_close(nxt,own)
    assert r.gross_quote==D("-640") and r.gross_home is None
    assert r.net_r is None and not r.monetary_valuation_known and r.keep_risk_reservation

@pytest.mark.parametrize("t",[datetime(2019,1,9,21,45,tzinfo=timezone.utc),
                              datetime(2019,7,10,20,45,tzinfo=timezone.utc)])
def test_wednesday_rollover_dst_charged_before_same_time_exit(t):
    b=candle(t);costs=replace(ZERO,annual_financing_debit=D(".05"))
    trade,quotes=start(i=intent(t=t),b=b,costs=costs)
    trade.on_close(b,quotes)
    cutoff=t+BAR
    exitq=q("EUR_USD",cutoff,"1.09900","1.09920")
    r=trade.on_open(exitq,{"EUR_USD":exitq})
    assert r.exit.reason=="STOP_OPEN"
    assert len(r.rollovers)==1 and r.rollovers[0].cutoff==cutoff and r.rollovers[0].charged_days==3
    expected=D("109920")*D(".05")*3/365
    assert r.financing_home==expected
    assert r.net_home==r.gross_home-expected

def test_unknown_financing_gap_no_future_quote():
    t=datetime(2019,1,9,21,45,tzinfo=timezone.utc)
    b=candle(t);trade,quotes=start(i=intent(t=t),b=b,costs=replace(ZERO,annual_financing_debit=D(".05")))
    trade.on_close(b,quotes)
    later=q("EUR_USD",t+2*BAR,"1.09900","1.09920")
    calls=[]
    def lookup(cutoff):
        calls.append(cutoff);return {"EUR_USD":later} # deliberately wrong time
    r=trade.on_open(later,{"EUR_USD":later},rollover_lookup=lookup)
    assert calls==[t+BAR]
    assert r.financing_home is None and r.net_r is None and r.keep_risk_reservation

def test_weekend_gap_nominal_closed_and_terminal_mark():
    fri=datetime(2019,1,11,21,45,tzinfo=timezone.utc)
    sun=datetime(2019,1,13,22,tzinfo=timezone.utc)
    g=gap_between(fri+BAR,sun)
    assert g.nominal_open_slots==0 and g.missing_slots==192 and g.classification=="NOMINAL_WEEK_CLOSED"
    b=candle();r=simulate_intent(intent(),[b],T+BAR,POL,ZERO,"1","USD")
    assert r.status=="OPEN_UNRESOLVED" and r.trade.keep_risk_reservation
    assert r.trade.mark.gross_quote==D("-.00012")
    missing=simulate_intent(intent(),[candle(T+BAR)],T+2*BAR,POL,ZERO,"1","USD")
    assert missing.reason=="ENTRY_GAP_CANCELLED"

def test_setup_duplicate_and_fault_never_retried():
    b=candle();j=SetupJournal()
    trade,quotes=start(b=b,journal=j)
    with pytest.raises(IngestError,match="ENTRY_DUPLICATE_SETUP"):
        Trade(trade.plan,"1","USD",quotes,j)
    with pytest.raises(IngestError,match="CLOSE_WITHOUT_MATCHING_OPEN"):
        trade.on_close(candle(T+BAR),quotes)
    with pytest.raises(IngestError,match="TRANSITION_FAULT_KEEP_RESERVATION"):
        trade.on_close(b,quotes)
    j2=SetupJournal();i=intent()
    assert j2.claim(i);j2.outcome_unknown(i);assert not j2.claim(i)

def test_stress_spread_conservative_envelope_not_observed():
    costs=replace(ZERO,id="STRESS",spread_multiple=D("1.5"))
    b=candle(bid=("1.10000","1.10040","1.09964","1.10010"),
             ask=("1.10010","1.10050","1.09974","1.10020"))
    assert intrabar_exit(plan(b=b),b) is None
    trade,quotes=start(b=b,costs=costs)
    result=trade.on_close(b,quotes)
    assert result.exit.reason=="STOP_INTRABAR"
    assert result.exit.path_assumption=="CONSERVATIVE_SPREAD_ENVELOPE_NOT_OBSERVED"
    assert result.exit.stress_stop_certainty=="POSSIBLE_ONLY"
    assert result.mae_possible_quote_per_unit is None
    assert prepare_entry(intent(),T,candle().opening(),POL,costs).reason=="ENTRY_SPREAD_LIMIT"

def test_determinism_prefix_and_open_only_plan():
    b=candle();later=targetbar(T+BAR)
    one=simulate_intent(intent(),[b,later],T+BAR,POL,ZERO,"1","USD")
    two=simulate_intent(intent(),[b],T+BAR,POL,ZERO,"1","USD")
    assert one==two and one.status=="OPEN_UNRESOLVED"
    a=simulate_intent(intent(),[b,later],T+2*BAR,POL,ZERO,"1","USD")
    assert a==simulate_intent(intent(),[b,later],T+2*BAR,POL,ZERO,"1","USD")
    # Same opening, radically different future extrema, identical plan.
    assert plan(b=b)==plan(b=targetbar())
    assert SPREAD_ONLY.annual_financing_debit==0 and SPREAD_ONLY.entry_slip==0

def test_rounding_atr_floor_and_no_synthetic_ohlc():
    p=plan(intent(atr=".000101"))
    assert p.planned_risk_per_unit==D(".00030")
    with pytest.raises(IngestError,match="OHLC_INVALID"):
        candle(bid=("1.10000","1.09900","1.09990","1.10010"))
    with pytest.raises(IngestError,match="NATIVE_COMPLETE"):
        Bar.from_row({"complete":False,"granularity":"M15"})

def test_intent_adapter_from_frozen_signal_trace():
    from research.backtest.signal_engine.engine import BarTrace,DirectionTrace
    signal={"instrument":"EUR_USD","direction":"LONG","grade":"B","score":71.0,
            "timestamp":T.isoformat(),"setup_id":"algin-setup-verified"}
    trace=BarTrace("EUR_USD",(T-BAR).isoformat(),None,(1.10,1.09,.0004),
        (DirectionTrace("LONG","OBSERVED","OBSERVE_ONLY",{},71.0,"B",signal),
         DirectionTrace("SHORT","REJECTED","TREND_OR_RESET")),"LONG")
    i=Intent.from_trace(trace)
    assert i.decision_time==T and i.atr==D(".0004") and i.setup_id=="algin-setup-verified"
    with pytest.raises(IngestError,match="NO_SELECTED_SIGNAL"):
        Intent.from_trace(replace(trace,selected_direction=None))

def test_exclusive_horizon_never_charges_later_cutoff_or_peeks():
    t=datetime(2019,1,9,21,45,tzinfo=timezone.utc)
    b=candle(t);seen=[]
    def lookup(event,phase):
        seen.append((event,phase))
        if event>=t+BAR and phase=="OPEN":
            raise AssertionError("future open")
        return {}
    r=simulate_intent(intent(t=t),[b],t+BAR,POL,replace(ZERO,annual_financing_debit=D(".05")),"1","USD",quote_at=lookup)
    assert r.status=="OPEN_UNRESOLVED" and r.trade.financing==()
    assert seen==[(t,"OPEN"),(t+BAR,"CLOSE")]

def test_stress_guaranteed_stop_and_target_bounds():
    c=replace(ZERO,id="STRESS",spread_multiple=D("1.5"))
    b=candle(bid=("1.10000","1.10040","1.09950","1.10010"),
             ask=("1.10010","1.10050","1.09960","1.10020"))
    e=intrabar_exit(plan(b=b,costs=c),b)
    assert e.stress_stop_certainty=="GUARANTEED_BOUND"
    first=candle(bid=("1.10000","1.10040","1.09990","1.10010"),
                 ask=("1.10010","1.10050","1.10000","1.10020"))
    trade,quotes=start(b=first,costs=c)
    assert trade.on_close(first,quotes) is None
    nxt=candle(T+BAR,("1.10185","1.10210","1.10180","1.10200"),
                      ("1.10195","1.10220","1.10190","1.10210"))
    opening={"EUR_USD":nxt.opening()}
    assert trade.on_open(nxt.opening(),opening) is None
    result=trade.on_close(nxt,opening)
    assert result.exit.reason=="TARGET_INTRABAR" and result.exit.fill==trade.plan.target
    assert result.exit.path_assumption=="CONSERVATIVE_SPREAD_ENVELOPE_NOT_OBSERVED"

def test_R_size_independent_under_proportional_fees_and_plan_ledger():
    b=stopbar()
    a,qa=start(b=b,costs=FEES,qty="1")
    z,qz=start(b=b,costs=FEES,qty="100000")
    x,y=a.on_close(b,qa),z.on_close(b,qz)
    assert x.net_r==y.net_r and x.gross_r==y.gross_r
    assert y.plan.entry_fill==D("1.10022") and y.plan.entry_spread_pips==2
    assert y.plan.session_name=="London" and not y.plan.broker_tradeability_verified
    assert y.entry_commission_usd==y.exit_commission_usd==D("3.8507")
    assert not z.reservation_required
