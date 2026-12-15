"""Full integration replay, with no broker access and engineering-only scope."""
from collections import Counter
from datetime import datetime
from decimal import Decimal as D
import hashlib,json
from pathlib import Path
from ..data_pipeline.diagnose_pilot import require
from ..execution_engine.models import BAR,Costs
from ..execution_engine.fills import SetupJournal
from ..execution_engine.replay import simulate_intent
from ..execution_engine.lifecycle import Result
from ..portfolio_engine.engine import Portfolio
from ..portfolio_engine.rules import Profile,Limits
from ..portfolio_engine.ledger import Ledger,canon
from ..portfolio_engine.replay import run_grid
from ..statistics_engine.metrics import portfolio_report,frame,summarize,breakdown,streak
from ..statistics_engine.inference import infer
from ..data_pipeline.oanda_mba import INSTRUMENTS
from .signals import Router
from .verification import check_trade

# Non-performance engineering choices, not the proposed full-cost base or
# verified historical margin. Public output never includes P/L or equity.
def settings():
    path=Path(__file__).resolve().parents[1]/"portfolio_account.json"
    account=json.loads(path.read_text())
    require(account["status"]=="CONFIRMED_BY_USER_FOR_HISTORICAL_SIMULATION_ONLY" and
            account["initial_capital"]=="10000" and account["currency"]=="USD" and
            account["real_account"] is False and account["cost_rates_approved"] is False,
            "INTEGRATION_ACCOUNT_SCOPE")
    return Profile.frozen("R0_REFERENCE"),Costs.proposed("SPREAD_ONLY_DIAGNOSTIC"),{
        k:Limits.synthetic(k) for k in INSTRUMENTS},D(account["initial_capital"]),account["currency"]

def sha(obj):
    return hashlib.sha256(canon(obj)).hexdigest()

def records(path):
    with path.open("rb") as f:
        for line in f:yield json.loads(line)

def regime_breakdown(df,results,router):
    require(len(df)==len(results),"INTEGRATION_VOLATILITY_COUNT")
    labels=[]
    for ix,r in enumerate(results):
        require((df.iloc[ix]["pair"],df.iloc[ix]["setup_id"])==(r.pair,r.setup_id),"INTEGRATION_VOLATILITY_BINDING")
        labels.append(router.regimes[(r.pair,r.setup_id,r.plan.intent.candle_time)])
    f=df.assign(volatility_regime=labels)
    return {k:summarize(f[f["volatility_regime"]==k]) for k in ("UNKNOWN","LT_2","2_TO_2_5","2_5_TO_3","GE_3")}

def portfolio_run(data,path,*,cut=None):
    profile,costs,limits,capital,home=settings()
    router=Router(data,cut=cut)
    boundary=cut or data.end;prefix_head=None;prefix_count=0
    # Private bounded file, no ledger accumulation in RAM and no stdout rows.
    with Path(path).open("xb") as f:
        def sink(line):
            nonlocal prefix_head,prefix_count
            f.write(line);r=json.loads(line);t=datetime.fromisoformat(r["event_time"])
            if t<boundary or (t==boundary and r["phase"]=="CLOSE"):
                prefix_head=r["sha256"];prefix_count+=1
        ledger=Ledger(retain=False,sink=sink)
        p=Portfolio(profile,costs,limits,capital,home,data.start,ledger=ledger)
        outcome=run_grid(p,{k:iter(s.bars) for k,s in data.series.items()},data.end,router)
    sig=router.finish()
    require(sum(outcome.funnel.values())==sig["emitted"],"INTEGRATION_PORTFOLIO_DECISION_COUNT")
    years=list(range(data.start.year,(data.end-BAR).year+1))
    report,df=portfolio_report(records(Path(path)),expected_head=outcome.ledger_sha256,
                               expected_count=outcome.ledger_events,years=years,pairs=INSTRUMENTS)
    require(report["trade_counts"]["closed"]==outcome.closed and report["funnel_first_reason"]==outcome.funnel and
            report["sizing_limiters"]==outcome.sizing_limiters,"INTEGRATION_STATISTICS_RECONCILIATION")
    require(report["portfolio_drawdown"]["max_observed_drawdown_pct"]==float(outcome.max_observed_drawdown_pct),
            "INTEGRATION_NAV_DRAWDOWN_RECONCILIATION")
    checked=sum(check_trade(r,data,profile.entry) for r in p.results)
    report["volatility_regime"]=regime_breakdown(df,p.results,router)
    # Deterministic exercise of statistical pipeline; not sufficient draws for any decision.
    report["inference_engineering"]=infer(df,data.start,data.end,seed=187,draws=100,confidence=.95)
    report["signal_funnel"]=sig
    report["coverage"]=data.coverage()
    return {"ledger_sha256":outcome.ledger_sha256,"ledger_events":outcome.ledger_events,
            "prefix_head":prefix_head,"prefix_events":prefix_count,"trace_sha256":sig["trace_sha256"],
            "prefix_trace_sha256":sig["prefix_trace_sha256"],"report_sha256":sha(report),
            "spot_checks":checked,"report":report},router

def signal_only(data,router):
    """One normalized R per unique selected setup; not a shared NAV.
    Isolated trade scans cannot affect chronological portfolio admissions.
    """
    profile,costs,_,_,home=settings()
    seen=set();j=SetupJournal();results=[];counts=Counter();audit=hashlib.sha256()
    for c in router.candidates:
        i=c.intent;key=(i.pair,i.setup_id)
        if key in seen:counts["DUPLICATE_SELECTED_SETUP"]+=1;continue
        seen.add(key);s=data.series[i.pair]
        from bisect import bisect_left
        start=bisect_left(s.times,i.decision_time+costs.delay_bars*BAR)
        from itertools import islice
        r=simulate_intent(i,islice(s.bars,start,None),data.end,profile.entry,costs,D(1),home,
                          quote_at=data.quotes,journal=j)
        counts[r.status+":"+r.reason]+=1
        audit.update(canon({"intent":i,"replay":r})+b"\n")
        if r.status=="CLOSED_MODELED":
            require(isinstance(r.trade,Result),"INTEGRATION_DIAGNOSTIC_TRADE_TYPE")
            check_trade(r.trade,data,profile.entry);results.append(r.trade)
    # Sort by modeled recognition time, winners first at same time as DH;
    # stable tie-break; this diagnostic imposes no risk gates or capital.
    def order(r):
        return (r.exit.recognized_at,0 if r.net_home is not None and r.net_home>0 else
                1 if r.net_home==0 else 2 if r.net_home is not None else 3,r.pair,r.setup_id)
    results.sort(key=order)
    df=frame(json.loads(canon(r)) for r in results)
    years=list(range(data.start.year,(data.end-BAR).year+1))
    report={"status":"SIGNAL_ONLY_ENGINEERING_NOT_PORTFOLIO_NAV","candidate_outcomes":dict(counts),
            "unique_selected_setups":len(seen),"summary":summarize(df),"streak":streak(df),
            "breakdown":breakdown(df,years=years,pairs=INSTRUMENTS),
            "volatility_regime":regime_breakdown(df,results,router),
            "inference_engineering":infer(df,data.start,data.end,seed=187,draws=100,confidence=.95),
            "trade_audit_sha256":audit.hexdigest(),"coverage_verified":False,"acceptance_certified":False}
    require(sum(counts.values())==len(router.candidates),"INTEGRATION_DIAGNOSTIC_DECISION_COUNT")
    return {"spot_checks":len(results),"report_sha256":sha(report),"report":report}
