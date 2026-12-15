"""Full development descriptive replay; immutable R0 strategy and native model."""
from collections import Counter
from bisect import bisect_left
from decimal import Decimal as D
import hashlib,json
from pathlib import Path
from ..data_pipeline.diagnose_pilot import require
from ..data_pipeline.oanda_mba import INSTRUMENTS
from ..execution_engine.models import BAR
from ..execution_engine.fills import SetupJournal
from ..execution_engine.replay import simulate_intent
from ..execution_engine.lifecycle import Result
from ..portfolio_engine.engine import Portfolio
from ..portfolio_engine.ledger import Ledger,canon
from ..portfolio_engine.replay import run_grid
from ..integration_engine.signals import Router
from ..integration_engine.replay import records,regime_breakdown,sha
from ..statistics_engine.metrics import portfolio_report,frame,summarize,breakdown,streak
from ..statistics_engine.inference import infer
from .verification import verify_result

def positive_strata(groups):
    # All declared strata remain denominator; zero/unknown not evidence.
    supported=[s for s in groups.values() if s["known"]>0 and s["unknown"]==0]
    positive=sum(s["expectancy_r"]>0 for s in supported)
    return {"declared":len(groups),"with_known_and_no_unknown":len(supported),
            "positive":positive,"fraction_of_all_declared":positive/len(groups) if groups else None,
            "independent_support_verified":False}

def observations(report):
    return {k:positive_strata(report["breakdown"][k]) for k in ("year","pair")}

def run_portfolio(data,output,profile,costs,limits,capital,home,statistics):
    router=Router(data)
    with (output/"portfolio.jsonl").open("xb") as f:
        ledger=Ledger(retain=False,sink=f.write)
        p=Portfolio(profile,costs,limits,capital,home,data.start,ledger=ledger)
        outcome=run_grid(p,{k:iter(s.bars) for k,s in data.series.items()},data.end,router)
    sig=router.finish()
    # All traces are consumed; no later engine execution or forward reroute.
    router.engines.clear()
    require(sum(outcome.funnel.values())==sig["emitted"],"BASELINE_PORTFOLIO_DECISION_COUNT")
    years=list(range(data.start.year,(data.end-BAR).year+1))
    report,df=portfolio_report(records(output/"portfolio.jsonl"),expected_head=outcome.ledger_sha256,
                               expected_count=outcome.ledger_events,years=years,pairs=INSTRUMENTS)
    require(report["trade_counts"]["closed"]==outcome.closed and report["funnel_first_reason"]==outcome.funnel
            and report["sizing_limiters"]==outcome.sizing_limiters,"BASELINE_PORTFOLIO_REPORT")
    require(report["portfolio_drawdown"]["max_observed_drawdown_pct"]==float(outcome.max_observed_drawdown_pct),
            "BASELINE_NAV_DRAWDOWN_RECONCILIATION")
    n=sum(verify_result(r,data,profile.entry,costs) for r in p.results)
    require(n==outcome.closed,"BASELINE_SPOT_CHECK_COUNT")
    report["volatility_regime"]=regime_breakdown(df,p.results,router)
    report["inference"]=infer(df,data.start,data.end,**statistics)
    report["signal_funnel"]=sig
    report["positive_strata"]=observations(report)
    report["raw_first_touch_cost_checks"]=n
    report["modeled_outcome_status"]=outcome.status
    report["historical_performance_certified"]=False
    return report,router

def run_signal_only(data,output,router,profile,costs,home,statistics):
    seen=set();journal=SetupJournal();results=[];counts=Counter();audit=hashlib.sha256()
    with (output/"signal-only.jsonl").open("xb") as f:
        for c in router.candidates:
            i=c.intent;key=(i.pair,i.setup_id)
            if key in seen:counts["DUPLICATE_SELECTED_SETUP"]+=1;continue
            seen.add(key);s=data.series[i.pair]
            start=bisect_left(s.times,i.decision_time+costs.delay_bars*BAR)
            r=simulate_intent(i,(s.bars[j] for j in range(start,len(s.bars))),data.end,
                              profile.entry,costs,D(1),home,quote_at=data.quotes,journal=journal)
            counts[r.status+":"+r.reason]+=1
            line=canon({"intent":i,"replay":r})+b"\n";f.write(line);audit.update(line)
            if r.status=="CLOSED_MODELED":
                require(isinstance(r.trade,Result),"BASELINE_DIAGNOSTIC_TRADE_TYPE")
                verify_result(r.trade,data,profile.entry,costs);results.append(r.trade)
    def order(r):
        return (r.exit.recognized_at,0 if r.net_home is not None and r.net_home>0 else
                1 if r.net_home==0 else 2 if r.net_home is not None else 3,r.pair,r.setup_id)
    results.sort(key=order)
    df=frame(json.loads(canon(r)) for r in results)
    years=list(range(data.start.year,(data.end-BAR).year+1))
    report={"status":"SIGNAL_ONLY_NOT_PORTFOLIO_NAV","candidate_outcomes":dict(counts),
            "unique_selected_setups":len(seen),"selected_candidates_including_duplicates":len(router.candidates),
            "summary":summarize(df),"streak":streak(df),
            "breakdown":breakdown(df,years=years,pairs=INSTRUMENTS),
            "volatility_regime":regime_breakdown(df,results,router),
            "inference":infer(df,data.start,data.end,**statistics),
            "trade_audit_sha256":audit.hexdigest(),"raw_first_touch_cost_checks":len(results),
            "coverage_verified":False,"acceptance_certified":False}
    require(sum(counts.values())==len(router.candidates),"BASELINE_DIAGNOSTIC_DECISION_COUNT")
    report["positive_strata"]=observations(report)
    return report

def public_report(portfolio,signal):
    """Only allowlisted aggregates. Never include raw ledger/events or episode time."""
    portfolio_keys=("status","provenance","trade_counts","summary","breakdown","streak",
                    "initial_capital","final_balance","final_nav","funnel_first_reason","sizing_limiters",
                    "uncertainty_flags","max_observed_reservations_and_margin","coverage_verified",
                    "acceptance_certified","volatility_regime","inference","signal_funnel","positive_strata",
                    "raw_first_touch_cost_checks","modeled_outcome_status","historical_performance_certified")
    signal_keys=("status","candidate_outcomes","unique_selected_setups","selected_candidates_including_duplicates",
                 "summary","streak","breakdown","volatility_regime","inference","trade_audit_sha256",
                 "raw_first_touch_cost_checks","coverage_verified","acceptance_certified","positive_strata")
    p={k:portfolio[k] for k in portfolio_keys};s={k:signal[k] for k in signal_keys}
    for key in ("portfolio_drawdown","balance_drawdown"):
        d=portfolio[key];episodes=d["episodes"]
        p[key]={**{k:v for k,v in d.items() if k!="episodes"},
                "episode_count":len(episodes),"recovered_count":sum(e["recovered"] for e in episodes),
                "unrecovered_count":sum(not e["recovered"] for e in episodes),
                "crosses_unknown_count":sum(e["crosses_unknown"] for e in episodes),
                "longest_unrecovered_observed_seconds":max((e["seconds_from_peak"] for e in episodes
                                                            if not e["recovered"]),default=None)}
    # No raw prices, IDs, quantities, or precise trade/episode timestamps.
    banned={"setup_id","entry_at","candle_time","recognized_at","bar_open","event_time","peak_at","end_at",
            "first_underwater_at","entry_plan","native_open","plan","quantity","rollovers","ledger_records",
            "margin_rate","account_id","access_token"}
    def audit(o):
        if isinstance(o,dict):
            require(not set(o)&banned,"BASELINE_PUBLIC_PRIVATE_FIELD")
            for v in o.values():audit(v)
        elif isinstance(o,(list,tuple)):
            for v in o:audit(v)
    payload={"R0_PORTFOLIO":p,"SIGNAL_ONLY":s}
    audit(payload)
    return payload
