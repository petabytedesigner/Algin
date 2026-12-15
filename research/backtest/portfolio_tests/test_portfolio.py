from datetime import datetime,timedelta,timezone
from decimal import Decimal as D
from dataclasses import replace
import pytest
from research.backtest.execution_engine.models import BAR,Bar,OHLC,Intent,Costs,spec
from research.backtest.data_pipeline.oanda_mba import INSTRUMENTS,IngestError
from research.backtest.data_pipeline.fx_conversion import Quote,ZERO
from research.backtest.portfolio_engine.rules import Profile,Limits,Candidate,Reservation,Book,sized_units
from research.backtest.portfolio_engine.ledger import verify
from research.backtest.portfolio_engine.engine import Portfolio,day_key
from research.backtest.portfolio_engine.replay import run_grid

T=datetime(2019,1,7,10,tzinfo=timezone.utc)
CAP=D("10000")
COST=Costs("SYNTHETIC_ZERO",0,0,0,0,1,0)
PRICES={"EUR_USD":"1.10000","GBP_USD":"1.25000","AUD_USD":"0.70000","NZD_USD":"0.65000",
        "USD_CAD":"1.35000","USD_JPY":"150.000","EUR_JPY":"165.000","GBP_JPY":"187.500"}

def profile(name="R1_RESEARCH",mode="OFF_DIAGNOSTIC",style="HARD_REVIEW"):
    return Profile.frozen(name) if name=="R0_REFERENCE" else Profile.frozen(name,streak_mode=mode,drawdown_style=style)
def limits(rate=".01"):
    return {k:Limits.synthetic(k,rate=rate) for k in INSTRUMENTS}
def b(pair,t,*,opening=None,move="SAFE"):
    pip=spec(pair).pip;p=D(PRICES[pair]) if opening is None else D(opening)
    low=p-pip;high=p+2*pip;close=p
    if move=="STOP":low=p-20*pip
    if move=="TARGET":high=p+50*pip
    return Bar(pair,t,OHLC(p,high,low,close),OHLC(p+pip,high+pip,low+pip,close+pip))
def bars(t,*,alter=None,omit=()):
    alter=alter or {}
    return {k:b(k,t,**alter.get(k,{})) for k in INSTRUMENTS if k not in omit}
def opens(rows):return {k:v.opening() for k,v in rows.items()}
def c(pair,t=T,grade="A",score=None,direction="LONG",key=None):
    return Candidate(Intent(pair,direction,grade,key or pair+"-"+str(t.timestamp()),t-BAR,spec(pair).pip*10),
        D(str(score if score is not None else (85 if grade=="A" else 70))))
def seeded(p=None,t=T,costs=COST,lim=None,home="USD"):
    z=Portfolio(p or profile(),costs,lim or limits(),CAP,home,t-BAR)
    pre=bars(t-BAR);z.step(t-BAR,{},opens(pre))
    return z,pre
def admission(z,t,prior,current,candidates=()):
    return z.step(t,prior,opens(current),candidates)
def keys(z):return {r.intent.pair for r in z.book.items.values()}

def test_frozen_rules_and_explicit_recovery_selection():
    r0=profile("R0_REFERENCE");r1=profile()
    assert (r0.grade_a,r0.grade_b,r0.total,r0.currency,r0.max_active)==(D(1),D(".5"),D(1),D(1),3)
    assert (r1.grade_a,r1.grade_b,r1.total,r1.currency,r1.max_active)==(D(".75"),D(".5"),D(3),D(2),4)
    assert r1.b_by_a==(3,3,2,1,0)
    with pytest.raises(IngestError,match="EXPLICIT_LOCK"):Profile.frozen("R1_RESEARCH")
    with pytest.raises(IngestError,match="R0_OVERRIDE"):Profile.frozen("R0_REFERENCE",streak_mode="OFF_DIAGNOSTIC")
    half=profile(mode="HALF_AFTER_3_UNTIL_WIN")
    assert half.grade_risk("A",3)==D(".375") and half.grade_risk("B",3)==D(".25")

def test_A_priority_before_B_r0_total_cap():
    z,pre=seeded(profile("R0_REFERENCE"));now=bars(T)
    snap=admission(z,T,pre,now,[c("GBP_USD",grade="B"),c("EUR_USD",score=80)])
    assert keys(z)=={"EUR_USD"} and snap.grade_a==1 and snap.reserved_risk_pct==1
    assert z.funnel["ENTRY_MODELED"]==1 and z.funnel["MAX_TOTAL_RISK"]==1
    assert verify(z.ledger.records)==z.ledger.head

def test_four_A_R1_and_currency_risk_distribution():
    z,pre=seeded();now=bars(T)
    pairs=("EUR_JPY","GBP_JPY","AUD_USD","USD_CAD")
    snap=admission(z,T,pre,now,[c(k,score=89) for k in pairs]+[c("NZD_USD",grade="B")])
    assert keys(z)==set(pairs) and snap.grade_a==4 and snap.grade_b==0
    assert snap.reserved_risk_pct==3 and snap.gross_currency_risk_pct["USD"]==D("1.5")
    assert snap.gross_currency_risk_pct["JPY"]==D("1.5") and z.funnel["MAX_ACTIVE_TRADES"]==1
    assert snap.actual_initial_risk_pct is not None

def test_three_B_max_even_no_A_and_currency_cap_independent():
    z,pre=seeded();now=bars(T)
    snap=admission(z,T,pre,now,[c(k,grade="B") for k in ("EUR_JPY","GBP_JPY","AUD_USD","NZD_USD")])
    assert snap.grade_b==3 and snap.grade_a==0 and z.funnel["MAX_GRADE_B"]==1
    z,pre=seeded();snap=admission(z,T,pre,now,[c("EUR_USD",score=99),c("GBP_USD",score=95),c("AUD_USD",score=90)])
    assert snap.grade_a==2 and snap.reserved_risk_pct==D("1.5")
    assert z.funnel["MAX_CURRENCY_RISK"]==1 and snap.gross_currency_risk_pct["USD"]==D("1.5")

@pytest.mark.parametrize("a,bcount",[(0,3),(1,3),(2,2),(3,1),(4,0)])
def test_grade_mix_and_pending_unknown_reservations(a,bcount):
    p=profile();book=Book()
    pairs=("EUR_JPY","GBP_JPY","AUD_USD","USD_CAD","NZD_USD")
    for j in range(a+bcount):
        g="A" if j<a else "B";i=c(pairs[j],grade=g).intent;pct=p.grade_risk(g,0)
        # Explicit pending reserves a slot and nominal exposure.
        assert book.cap_reason(p,i,pct) is None
        r=Reservation(i,pct,"10","20","100");book.reserve(r)
        if j==0:book.transition(r.key,"OUTCOME_UNKNOWN")
    n=book.counts();assert n["A"]==a and n["B"]==bcount
    nexti=c(pairs[a+bcount],grade="B").intent
    assert book.cap_reason(p,nexti,p.grade_b) in ("MAX_ACTIVE_TRADES","MAX_GRADE_B","GRADE_A_B_COMBINATION")
    first=next(iter(book.items))
    with pytest.raises(IngestError,match="RELEASE_UNVERIFIED"):book.release_known(first)

def test_gross_currency_cap_no_directional_netting_and_duplicate():
    p=profile();book=Book()
    i=c("EUR_USD",direction="LONG").intent
    r=Reservation(i,D(".75"),"75","100","100");book.reserve(r);book.transition(r.key,"OPEN")
    k=c("GBP_USD",direction="SHORT").intent
    book.reserve(Reservation(k,D(".75"),"75","100","100"))
    gross,net=book.exposures()
    assert gross["USD"]==D("1.5") and net["USD"]==0
    assert book.cap_reason(p,c("AUD_USD").intent,p.grade_a)=="MAX_CURRENCY_RISK"
    assert book.cap_reason(p,c("EUR_USD",direction="SHORT").intent,p.grade_a)=="DUPLICATE_INSTRUMENT"

def test_sizing_margin_max_order_position_minimum_exact():
    l=Limits.synthetic("EUR_USD",rate=".05",step="1",max_order="10000")
    assert sized_units("100",".0015","100",".5",l,".5")== (D(100),"MARGIN")
    assert sized_units("100",".0015","1000000",".01",l,".5")== (D(10000),"MAX_ORDER")
    small=replace(l,max_position_units=D(500))
    assert sized_units("100",".0015","1000000",".01",small,".5")== (D(500),"MAX_POSITION")
    z,pre=seeded(lim={**limits(),"EUR_USD":Limits.synthetic("EUR_USD",rate="1",minimum="100000",
        max_order="1000000")});now=bars(T)
    admission(z,T,pre,now,[c("EUR_USD")])
    assert z.funnel["SIZE_BELOW_MINIMUM"]==1 and not z.active

def test_no_intrabar_lookahead_for_other_pair_admission():
    z,pre=seeded(profile("R0_REFERENCE"));first=bars(T)
    admission(z,T,pre,first,[c("EUR_USD")])
    second=bars(T+BAR,alter={"EUR_USD":{"move":"STOP"}})
    snap=admission(z,T+BAR,first,second,[c("GBP_USD",T+BAR,grade="B")])
    assert keys(z)=={"EUR_USD"} and z.closed==0 and z.funnel["MAX_TOTAL_RISK"]==1
    third=bars(T+2*BAR)
    snap=admission(z,T+2*BAR,second,third,[c("GBP_USD",T+2*BAR,grade="B")])
    assert z.closed==1 and keys(z)=={"GBP_USD"} and snap.loss_streak==1

def test_open_exit_releases_before_same_timestamp_new_entry():
    z,pre=seeded(profile("R0_REFERENCE"));first=bars(T)
    admission(z,T,pre,first,[c("EUR_USD")])
    stop=next(iter(z.active.values())).plan.stop
    second=bars(T+BAR,alter={"EUR_USD":{"opening":str(stop)}})
    snap=admission(z,T+BAR,first,second,[c("GBP_USD",T+BAR,grade="B")])
    assert z.closed==1 and keys(z)=={"GBP_USD"} and z.results[0].exit.phase=="OPEN"
    assert not z.results[0].keep_risk_reservation
    events=[x["kind"] for x in z.ledger.records if x["event_time"]==(T+BAR).isoformat()]
    assert events.index("TRADE_CLOSED_MODELED")<events.index("RESERVATION_PENDING")

def test_financing_and_commissions_cash_exactly_once_at_cutoff():
    t=datetime(2019,1,9,21,45,tzinfo=timezone.utc)
    costs=replace(COST,commission_per_100k_usd=D("3.5"),annual_financing_debit=D(".05"))
    z,pre=seeded(t=t,costs=costs);first=bars(t)
    admission(z,t,pre,first,[c("EUR_USD",t)])
    tr=next(iter(z.active.values()))
    assert z.cash==CAP-tr.entry_commission_home
    cutoff=t+BAR
    second=bars(cutoff,alter={"EUR_USD":{"opening":str(tr.plan.stop)}})
    admission(z,cutoff,first,second)
    r=z.results[0];assert r.net_home is not None
    assert abs(z.cash-(CAP+r.net_home))<D("1e-20") and len(r.rollovers)==1 and r.rollovers[0].charged_days==3
    kinds=[x["kind"] for x in z.ledger.records]
    assert kinds.count("ENTRY_COMMISSION")==kinds.count("FINANCING")==kinds.count("EXIT_CASH")==1
    assert abs(z.daily_downside+r.net_home)<D("1e-20")

def test_financing_grid_when_own_bar_absent_not_later_posted():
    t=datetime(2019,1,9,21,45,tzinfo=timezone.utc)
    z,pre=seeded(t=t,costs=replace(COST,annual_financing_debit=D(".05")))
    first=bars(t);admission(z,t,pre,first,[c("EUR_JPY",t)])
    second=bars(t+BAR,omit=("EUR_JPY",));admission(z,t+BAR,first,second)
    assert z.last_snapshot.nav is None and z.cash<CAP
    event=[x for x in z.ledger.records if x["kind"]=="FINANCING"]
    assert len(event)==1 and event[0]["event_time"]==(t+BAR).isoformat()
    third=bars(t+2*BAR);admission(z,t+2*BAR,second,third)
    assert len([x for x in z.ledger.records if x["kind"]=="FINANCING"])==1
    assert "UNKNOWN_NOMINAL_OPEN_GAP_PATH" in z.uncertainties

def test_unknown_exit_conversion_retains_slot_blocks_future_entries():
    z,pre=seeded();first=bars(T);admission(z,T,pre,first,[c("EUR_JPY")])
    second=bars(T+BAR,alter={"EUR_JPY":{"move":"STOP"}},omit=("USD_JPY",))
    snap=admission(z,T+BAR,first,second,[c("GBP_USD",T+BAR)])
    assert snap.nav is None and z.funnel["PORTFOLIO_VALUATION_UNKNOWN"]==1
    third=bars(T+2*BAR);snap=admission(z,T+2*BAR,second,third,[c("AUD_USD",T+2*BAR)])
    assert z.closed==1 and z.results[0].net_r is None and snap.balance is None
    assert snap.reserved_slots==1 and next(iter(z.book.items.values())).status=="OUTCOME_UNKNOWN"
    assert z.funnel["PORTFOLIO_VALUATION_UNKNOWN"]==2

def test_R0_streak_lock_and_R1_half_until_win():
    p=profile("R0_REFERENCE");z,prior=seeded(p)
    for j,pair in enumerate(("EUR_USD","GBP_USD","AUD_USD")):
        t=T+j*BAR;current=bars(t,alter={pair:{"move":"STOP"}})
        admission(z,t,prior,current,[c(pair,t,grade="B")]);prior=current
    t=T+3*BAR;current=bars(t)
    snap=admission(z,t,prior,current,[c("NZD_USD",t,grade="B")])
    assert snap.loss_streak==3 and z.funnel["LOSS_STREAK_LOCK"]==1 and not z.active
    z,prior=seeded(profile(mode="HALF_AFTER_3_UNTIL_WIN"))
    for j,pair in enumerate(("EUR_USD","GBP_USD","AUD_USD")):
        t=T+j*BAR;current=bars(t,alter={pair:{"move":"STOP"}})
        admission(z,t,prior,current,[c(pair,t,grade="B")]);prior=current
    t=T+3*BAR;current=bars(t,alter={"EUR_JPY":{"move":"TARGET"}})
    snap=admission(z,t,prior,current,[c("EUR_JPY",t)])
    assert snap.loss_streak==3 and snap.reserved_risk_pct==D(".375")
    t+=BAR;nextbar=bars(t);snap=admission(z,t,current,nextbar,[c("GBP_JPY",t)])
    assert snap.loss_streak==0 and snap.reserved_risk_pct==D(".75")

def test_day_reset_no_win_netting_and_drawdown_review():
    t=datetime(2019,1,7,21,45,tzinfo=timezone.utc)
    z,prior=seeded(profile("R0_REFERENCE"),t=t);first=bars(t)
    admission(z,t,prior,first,[c("EUR_USD",t)])
    # Open gap risk > 2%, but < 5%, so daily entry gate wins.
    tr=next(iter(z.active.values()));drop=tr.plan.entry_fill-D(".0040")
    t+=BAR;second=bars(t,alter={"EUR_USD":{"opening":str(drop)}})
    snap=admission(z,t,first,second)
    assert snap.daily_realized_downside>CAP*D(".02")
    assert snap.drawdown_pct<D(5)
    prior=second;t+=BAR
    while t<datetime(2019,1,8,0,tzinfo=timezone.utc):
        current=bars(t);admission(z,t,prior,current);prior=current;t+=BAR
    current=bars(t);snap=admission(z,t,prior,current,[c("AUD_USD",t,grade="B")])
    assert snap.day=="2019-01-08" and snap.day_start_nav==CAP+z.results[0].net_home
    assert snap.daily_realized_downside==0 and snap.grade_b==1
    z,prior=seeded();first=bars(T);admission(z,T,prior,first,[c("EUR_USD")])
    tr=next(iter(z.active.values()))
    second=bars(T+BAR,alter={"EUR_USD":{"opening":str(tr.plan.entry_fill-D(".0300"))}})
    snap=admission(z,T+BAR,first,second)
    assert snap.drawdown_pct>=10 and snap.hard_drawdown_lock

def test_same_pair_cooldown_and_setup_dedup():
    z,pre=seeded();first=bars(T,alter={"EUR_USD":{"move":"STOP"}})
    initial=c("EUR_USD",key="stable")
    admission(z,T,pre,first,[initial])
    second=bars(T+BAR);admission(z,T+BAR,first,second,[c("EUR_USD",T+BAR,key="new")])
    assert z.funnel["INSTRUMENT_COOLDOWN"]==1
    third=bars(T+2*BAR);admission(z,T+2*BAR,second,third,[c("EUR_USD",T+2*BAR,key="stable")])
    assert z.funnel["ENTRY_DUPLICATE_SETUP"]==1
    fourth=bars(T+3*BAR);snap=admission(z,T+3*BAR,third,fourth,[c("EUR_USD",T+3*BAR,key="fresh")])
    assert snap.grade_a==1 and z.funnel["ENTRY_MODELED"]==2

def test_delayed_entry_exact_open_and_horizon_no_forced_exit():
    z,pre=seeded(costs=replace(COST,delay_bars=1));first=bars(T)
    snap=admission(z,T,pre,first,[c("EUR_USD")]);assert snap.reserved_slots==0
    second=bars(T+BAR,omit=("EUR_USD",))
    snap=admission(z,T+BAR,first,second);assert snap.reserved_slots==0
    assert z.funnel["ENTRY_GAP_CANCELLED"]==1
    z,pre=seeded();first=bars(T)
    admission(z,T,pre,first,[c("EUR_USD")])
    result=z.finish(T+BAR,first)
    assert result.status=="MODEL_OPEN_UNRESOLVED" and result.closed==0 and result.unresolved==1
    assert result.snapshot.reserved_slots==1 and result.open_horizons[0][1].mark is not None

def test_prefix_determinism_hash_and_no_future_signal_data():
    start=T-BAR;h=T+2*BAR
    def run(end):
        z=Portfolio(profile(),COST,limits(),CAP,"USD",start)
        stream={k:[b(k,t,move="STOP" if k=="EUR_USD" and t==T+BAR else "SAFE")
                  for t in (start,T,T+BAR) if t<end] for k in INSTRUMENTS}
        def signal(t,prior):
            assert all(x.time+BAR==t for x in prior.values())
            return [c("EUR_USD",t)] if t==T else []
        return z,run_grid(z,stream,end,signal)
    a,full=run(h);b1,again=run(h);p,prefix=run(T+BAR)
    assert full==again and full.closed==1 and prefix.closed==0
    assert verify(a.ledger.records)==full.ledger_sha256==again.ledger_sha256
    assert [r for r in a.ledger.records if r["event_time"]<(T+BAR).isoformat()]==[
           r for r in p.ledger.records if r["event_time"]<(T+BAR).isoformat()]
    bad=[dict(x) for x in a.ledger.records];bad[0]={**bad[0],"kind":"TAMPER"}
    with pytest.raises(IngestError,match="HASH_MISMATCH"):verify(bad)

def test_grid_fail_closed_and_NY_day_DST():
    z,prior=seeded()
    with pytest.raises(IngestError,match="CLOSE_OPEN_SET_MISMATCH"):z.step(T,{},opens(bars(T)))
    with pytest.raises(IngestError,match="TERMINAL_OR_FAULTED"):z.step(T,prior,opens(bars(T)))
    winter=datetime(2019,1,9,22,tzinfo=timezone.utc);summer=datetime(2019,7,10,21,tzinfo=timezone.utc)
    for t in (winter,summer):
        assert day_key(t,"NY_1700_EXPERIMENT")!=day_key(t-timedelta(seconds=1),"NY_1700_EXPERIMENT")
    assert day_key(winter,"UTC_MIDNIGHT")==day_key(winter-timedelta(seconds=1),"UTC_MIDNIGHT")

def test_daily_lock_rejects_without_waiting_for_next_day_and_wins_do_not_offset():
    z,prior=seeded(profile("R0_REFERENCE"));first=bars(T)
    admission(z,T,prior,first,[c("EUR_USD")])
    tr=next(iter(z.active.values()))
    second=bars(T+BAR,alter={"EUR_USD":{"opening":str(tr.plan.entry_fill-D(".0040"))}})
    snap=admission(z,T+BAR,first,second,[c("AUD_USD",T+BAR,grade="B")])
    assert snap.daily_realized_downside>CAP*D(".02") and z.funnel["DAILY_LOSS_LOCK"]==1
    z,prior=seeded();first=bars(T,alter={"EUR_USD":{"move":"STOP"},"GBP_JPY":{"move":"TARGET"}})
    admission(z,T,prior,first,[c("EUR_USD"),c("GBP_JPY")])
    snap=admission(z,T+BAR,first,bars(T+BAR))
    losses=[x for x in z.results if x.net_home<0];wins=[x for x in z.results if x.net_home>0]
    assert len(losses)==len(wins)==1 and snap.balance>CAP
    assert snap.daily_realized_downside==-losses[0].net_home and snap.loss_streak==1

def test_account_confirmation_and_source_no_profile_change():
    import json
    from pathlib import Path
    doc=json.loads((Path(__file__).resolve().parents[1]/"portfolio_account.json").read_text())
    assert doc["currency"]=="USD" and D(doc["initial_capital"])==CAP
    assert doc["status"]=="CONFIRMED_BY_USER_FOR_HISTORICAL_SIMULATION_ONLY"
    assert doc["real_account"] is False and doc["cost_rates_approved"] is False

def test_rank_score_and_tie_deterministic_order():
    p=profile("R0_REFERENCE");z,pre=seeded(p)
    first=bars(T)
    admission(z,T,pre,first,[c("GBP_USD",score=88),c("EUR_USD",score=88),c("AUD_USD",score=89)])
    assert keys(z)=={"AUD_USD"}
    z,pre=seeded(p);admission(z,T,pre,first,[c("GBP_USD",score=88),c("EUR_USD",score=88)])
    assert keys(z)=={"EUR_USD"}
