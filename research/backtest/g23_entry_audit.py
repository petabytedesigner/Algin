"""G2/G3: independent execution-filter variants vs frozen F. Actions only."""
from bisect import bisect_left
from collections import Counter,defaultdict
from dataclasses import replace
from decimal import Decimal as D,ROUND_CEILING
from pathlib import Path
from importlib.metadata import version
import hashlib,json,os,platform,resource,sys,time

from data.market_sessions import MarketSessions
from .baseline_engine.inputs import load_development
from .baseline_engine.main import private_write,safe_code
from .baseline_engine.replay import observations
from .baseline_engine.verification import verify_result
from .data_pipeline.bulk import BRANCH
from .data_pipeline.diagnose_pilot import require
from .data_pipeline.full_audit import DATA_COMMIT
from .data_pipeline.oanda_mba import INSTRUMENTS
from .execution_engine.fills import SetupJournal
from .execution_engine.lifecycle import Result
from .execution_engine.models import BAR,Costs,spec
from .execution_engine.replay import simulate_intent
from .g1_score_audit import F_HASH,F_TRACE,ROOT,audit_public,distribution,reference
from .integration_engine.replay import regime_breakdown,sha
from .integration_engine.signals import Router
from .portfolio_engine.ledger import canon
from .portfolio_engine.rules import Profile
from .statistics_engine.inference import compare,infer
from .statistics_engine.metrics import breakdown,frame,streak,summarize

REL=D("0.12")
G2="G2_RELATIVE_SPREAD_12PCT_2016_2021"
G3="G3_OPTIONAL_SESSION_OFF_2016_2021"
BASE="F_REFERENCE_REPRODUCTION"

def stop_distance_pips(intent,entry):
    s=spec(intent.pair)
    distance=max(intent.atr*entry.atr_multiple,entry.minimum_stop_pips*s.pip)
    # Entry reference is on the native tick grid; the original SL rounds away
    # from the reference for both directions. Exact planned risk in pips.
    ticks=(distance/s.tick).to_integral_value(rounding=ROUND_CEILING)
    return ticks*s.tick/s.pip

def candidate_policy(mode,intent,entry):
    if mode==BASE:return entry
    if mode==G2:return replace(entry,max_spread_pips=REL*stop_distance_pips(intent,entry))
    if mode==G3:return replace(entry,sessions_enabled=False)
    raise ValueError("G23_UNKNOWN_TRIAL")

def protocol_check():
    f,_=reference()
    p=json.loads((ROOT/"G2_G3_ENTRY_PROTOCOL.json").read_text())
    auth=f["preregistration"]["authorization"]
    require(p["status"]=="PREREGISTERED_DEVELOPMENT_ONLY" and p["base_trial"]==auth["trial_id"] and
            p["base_aggregate_sha256"]==F_HASH and p["base_trace_sha256"]==F_TRACE and
            p["data_commit"]==DATA_COMMIT and p["scope"]==auth["scope"] and
            p["cost_scenario"]==auth["cost_scenario"]=="BASE_MODEL" and
            p["execution_profile"]==auth["profile"]=="R0_REFERENCE" and
            p["mode"]=="SIGNAL_ONLY_DEVELOPMENT" and p["management"]==auth["management"] and
            p["statistics"]==auth["statistics"] and
            p["paired_comparison"]=={"equivalence_r":.05,"min_nonempty_blocks":30} and
            [t["id"] for t in p["trials"]]==[G2,G3] and D(p["trials"][0]["relative_threshold"])==REL and
            p["publication"]==auth["publication"] and p["g1_not_adopted"] is True and
            all(p[k] is False for k in ("portfolio_variant_authorized","news_used",
                "validation_final_authorized","operational_code_changes_authorized")),
            "G23_PROTOCOL_DRIFT")
    g1=json.loads((ROOT/"evidence/G1_SCORE_FINAL.json").read_text())
    require(g1["status"]=="G1_COMPLETED_NOT_ADOPTED" and g1["baseline_trace_reproduced"] is True and
            g1["aggregate_sha256"]=="55552839b7caf73ac3602e96a1c1f7532e2423425c02603a18b5f6a434dbe334",
            "G23_G1_OUTCOME_NOT_BOUND")
    return f,p

def candidate_diagnostics(data,router,entry):
    groups=defaultdict(lambda:{"spreads":[],"ratios":[],"distances":[],"counts":Counter()})
    observed=set();sessions=MarketSessions()
    for c in router.candidates:
        i=c.intent;key=(i.pair,i.setup_id)
        if key in observed:continue
        observed.add(key)
        t=i.decision_time;b=data.series[i.pair].bar(t) if t<data.end else None
        names=("ALL",i.pair)
        for k in names:groups[k]["counts"]["selected"]+=1
        if b is None:
            for k in names:groups[k]["counts"]["missing_exact_open"]+=1
            continue
        q=b.opening();s=spec(i.pair)
        spread=(q.ask-q.bid)/s.pip
        distance=stop_distance_pips(i,entry);ratio=spread/distance
        abs_pass=spread<=entry.max_spread_pips;rel_pass=ratio<=REL
        weekly=sessions.market_week_open(t);session=sessions.can_trade(t)
        for k in names:
            g=groups[k];g["spreads"].append(float(spread));g["ratios"].append(float(100*ratio))
            g["distances"].append(float(distance));x=g["counts"];x["exact_open"]+=1
            x["absolute_spread_pass" if abs_pass else "absolute_spread_reject"]+=1
            x["relative_spread_pass" if rel_pass else "relative_spread_reject"]+=1
            x["session_pass" if session else "session_reject"]+=1
            x["weekly_pass" if weekly else "weekly_reject"]+=1
            x["joint_abs_and_session_pass" if abs_pass and session else "joint_abs_and_session_not_pass"]+=1
            x["joint_relative_and_session_pass" if rel_pass and session else "joint_relative_and_session_not_pass"]+=1
            x["outside_session_abs_pass"]+=int(weekly and not session and abs_pass)
            x["relative_pass_absolute_reject"]+=int(rel_pass and not abs_pass)
            x["absolute_pass_relative_reject"]+=int(abs_pass and not rel_pass)
    out={}
    for k in ("ALL",*INSTRUMENTS):
        g=groups[k];n=g["counts"];total=n["exact_open"]
        require(n["selected"]==total+n["missing_exact_open"] and total==len(g["spreads"]) and
                total==n["absolute_spread_pass"]+n["absolute_spread_reject"]==
                n["relative_spread_pass"]+n["relative_spread_reject"]==
                n["session_pass"]+n["session_reject"],"G23_SPREAD_AUDIT_COUNT")
        out[k]={"counts":dict(n),"opening_spread_pips":distribution(g["spreads"]) if total else None,
                "spread_pct_planned_stop":distribution(g["ratios"]) if total else None,
                "planned_stop_pips":distribution(g["distances"]) if total else None}
    require(out["ALL"]["counts"]["selected"]==len(observed),"G23_SELECTED_COUNT")
    return out

def replay_mode(mode,data,output,router,entry,costs,statistics):
    seen=set();journal=SetupJournal();results=[];counts=Counter();digest=hashlib.sha256()
    with (output/(mode+".jsonl")).open("xb") as stream:
        for c in router.candidates:
            i=c.intent;key=(i.pair,i.setup_id)
            if key in seen:counts["DUPLICATE_SELECTED_SETUP"]+=1;continue
            seen.add(key);s=data.series[i.pair]
            policy=candidate_policy(mode,i,entry)
            j=bisect_left(s.times,i.decision_time+costs.delay_bars*BAR)
            r=simulate_intent(i,(s.bars[k] for k in range(j,len(s.bars))),data.end,
                              policy,costs,D(1),"USD",quote_at=data.quotes,journal=journal)
            counts[r.status+":"+r.reason]+=1
            line=canon({"intent":i,"replay":r})+b"\n";stream.write(line);digest.update(line)
            if r.status=="CLOSED_MODELED":
                require(isinstance(r.trade,Result),"G23_TRADE_TYPE")
                verify_result(r.trade,data,policy,costs)
                require(r.trade.plan.entry_spread_pips<=policy.max_spread_pips,"G23_ENTRY_SPREAD_LIMIT_DRIFT")
                if mode==G2:
                    require(r.trade.plan.planned_risk_per_unit/spec(i.pair).pip==stop_distance_pips(i,entry),
                            "G23_RELATIVE_STOP_ROUNDING_DRIFT")
                results.append(r.trade)
    results.sort(key=lambda r:(r.exit.recognized_at,0 if r.net_home is not None and r.net_home>0 else
                1 if r.net_home==0 else 2 if r.net_home is not None else 3,r.pair,r.setup_id))
    df=frame(json.loads(canon(r)) for r in results)
    years=list(range(data.start.year,(data.end-BAR).year+1))
    report={"status":"SIGNAL_ONLY_NOT_PORTFOLIO_NAV","candidate_outcomes":dict(counts),
            "unique_selected_setups":len(seen),"selected_candidates_including_duplicates":len(router.candidates),
            "summary":summarize(df),"streak":streak(df),"breakdown":breakdown(df,years=years,pairs=INSTRUMENTS),
            "volatility_regime":regime_breakdown(df,results,router),"inference":infer(df,data.start,data.end,**statistics),
            "trade_audit_sha256":digest.hexdigest(),"raw_first_touch_cost_checks":len(results),
            "coverage_verified":False,"acceptance_certified":False}
    require(sum(counts.values())==len(router.candidates),"G23_MODE_DECISION_COUNT")
    report["positive_strata"]=observations(report)
    return report,df

def run(temp):
    started=time.monotonic();f,p=protocol_check();out=temp/"algin-g23-results"
    out.mkdir(mode=0o700)
    data,_=load_development(temp/"algin-g23-data")
    require(data.signatures==f["input_signatures"] and sha(data.signatures)==
            f["preregistration"]["input_signatures_sha256"],"G23_DATA_DRIFT")
    environment={"python":platform.python_version(),"runner_os":os.environ.get("RUNNER_OS"),
                 "runner_arch":os.environ.get("RUNNER_ARCH"),
                 "packages":{k:version(k) for k in ("numpy","pandas","pyarrow","pytest","tzdata")},
                 "requirements_sha256":hashlib.sha256((ROOT/"data_pipeline/requirements.txt").read_bytes()).hexdigest()}
    pre={"trial_ids":[G2,G3],"protocol_sha256":sha(p),"code_sha":os.environ["GITHUB_SHA"],
         "workflow_run_id":os.environ["GITHUB_RUN_ID"],"run_attempt":os.environ["GITHUB_RUN_ATTEMPT"],
         "data_commit":DATA_COMMIT,"input_signatures_sha256":sha(data.signatures),"environment_sha256":sha(environment),
         "base_aggregate_sha256":F_HASH,"state":"REGISTERED_BEFORE_TRACE_OR_PERFORMANCE"}
    private_write(out/"registered.json",pre)
    print("G23_REGISTERED "+json.dumps(pre,sort_keys=True),flush=True)
    router=Router(data);t=data.start
    while t<data.end:
        router.observe(t,{} if t==data.start else data.at(t-BAR));t+=BAR
    sig=router.finish();router.engines.clear()
    require(sig["trace_sha256"]==F_TRACE and sig==f["models"]["R0_PORTFOLIO"]["signal_funnel"],
            "G23_F_TRACE_DRIFT")
    entry=Profile.frozen(p["execution_profile"]).entry;costs=Costs.proposed(p["cost_scenario"])
    base,base_df=replay_mode(BASE,data,out,router,entry,costs,p["statistics"])
    require(base==f["models"]["SIGNAL_ONLY"],"G23_F_SIGNAL_ONLY_REPLAY_DRIFT")
    print("G23_EXACT_F_TRACE_AND_TRADE_AUDIT_REPRODUCED",flush=True)
    measures=candidate_diagnostics(data,router,entry)
    variants={};comparisons={}
    for trial in (G2,G3):
        report,df=replay_mode(trial,data,out,router,entry,costs,p["statistics"])
        variants[trial]=report
        comparisons[trial]=compare(base_df,df,data.start,data.end,**p["statistics"],**p["paired_comparison"])
        print("G23_TRIAL_RESULT "+json.dumps({"trial":trial,"closed":report["summary"]["closed"],
              "known":report["summary"]["known"],"expectancy_r":report["summary"]["expectancy_r"],
              "pf":report["summary"]["net_pf"]},sort_keys=True),flush=True)
    payload={"schema_version":1,"status":"G2_G3_COMPLETED_DESCRIPTIVE_NOT_ACCEPTANCE",
             "protocol":p,"preregistration":pre,"environment":environment,
             "native_rows":sum(len(s.rows) for s in data.series.values()),"baseline_trace_sha256":F_TRACE,
             "baseline_signal_only_trade_audit_sha256":base["trade_audit_sha256"],
             "baseline_exactly_reproduced":True,"candidate_diagnostics":measures,
             "baseline_signal_only":base,"variants":variants,"comparisons":comparisons,
             "historical_trials_total_in_new_backtest":4,"historical_trials_this_run":2,
             "baseline_reproduction_not_new_trial":True,"validation_or_final_read":False,
             "broker_calls":False,"news_used":False,"portfolio_variant_run":False,
             "historical_costs_verified":False,"coverage_and_independence_certified":False,"live_orders_authorized":False,
             "run_telemetry":{"elapsed_seconds":round(time.monotonic()-started,3),
                             "peak_rss_mib":round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024,2)}}
    audit_public(payload);private_write(out/"public_aggregate.json",payload)
    print("G23_COMPLETE "+sha(payload),flush=True)

def main():
    try:
        require(os.environ.get("GITHUB_ACTIONS")=="true" and os.environ.get("GITHUB_REPOSITORY")=="petabytedesigner/Algin" and
                os.environ.get("GITHUB_REF")==BRANCH and os.environ.get("GITHUB_RUN_ATTEMPT")=="1",
                "G23_ACTIONS_OR_BLIND_RETRY_FORBIDDEN")
        require(not any(os.environ.get(k) for k in ("OANDA_API_TOKEN","OANDA_ACCOUNT_ID","OANDA","DATA_REPO_TOKEN","GH_TOKEN")),
                "G23_CREDENTIAL_ENV")
        os.umask(0o077);run(Path(os.environ["RUNNER_TEMP"]).resolve());return 0
    except Exception as e:
        print("G23_BLOCKED "+safe_code(e),flush=True);return 3

if __name__=="__main__":
    sys.exit(main())
