"""G4: isolated simulated recovery policy versus frozen R0. No live changes."""
from collections import Counter
from dataclasses import asdict,replace
from decimal import Decimal as D
from pathlib import Path
from importlib.metadata import version
import hashlib,json,os,platform,resource,sys,time

from .baseline_engine.authorization import configuration
from .baseline_engine.inputs import load_development
from .baseline_engine.main import private_write,safe_code
from .baseline_engine.replay import run_portfolio,public_report
from .data_pipeline.bulk import BRANCH
from .data_pipeline.diagnose_pilot import require
from .data_pipeline.full_audit import DATA_COMMIT
from .g1_score_audit import F_HASH,F_TRACE,ROOT,audit_public,reference
from .integration_engine.replay import records,sha

TRIAL="G4_HALF_AFTER_3_UNTIL_WIN_2016_2021"
MODE="HALF_AFTER_3_UNTIL_WIN"
def variant(profile):
    p=replace(profile,streak_mode=MODE)
    a,b=asdict(profile),asdict(p)
    require(profile.name=="R0_REFERENCE" and profile.streak_mode=="LOCK" and profile.streak_limit==3 and
            {k for k in a if a[k]!=b[k]}=={"streak_mode"},"G4_PROFILE_DRIFT")
    return p

def protocol_check():
    f,_=reference()
    p=json.loads((ROOT/"G4_STREAK_PROTOCOL.json").read_text())
    auth=f["preregistration"]["authorization"]
    require(p["trial_id"]==TRIAL and p["status"]=="PREREGISTERED_DEVELOPMENT_ONLY" and
            p["base_trial"]==auth["trial_id"] and p["base_aggregate_sha256"]==F_HASH and
            p["base_trace_sha256"]==F_TRACE and p["data_commit"]==DATA_COMMIT and
            p["scope"]==auth["scope"] and p["cost_scenario"]==auth["cost_scenario"]=="BASE_MODEL" and
            p["profile"]==auth["profile"]=="R0_REFERENCE" and p["management"]==auth["management"] and
            p["statistics"]==auth["statistics"] and p["publication"]==auth["publication"] and
            p["account"]==auth["account"] and p["limits_provenance"]==auth["limits_provenance"] and
            p["single_factor"]=={"name":"streak_mode","baseline":"LOCK","variant":MODE,"streak_limit":3} and
            all(p[k] is False for k in ("news_used","validation_final_authorized","operational_code_changes_authorized")),
            "G4_PROTOCOL_DRIFT")
    return f,p

def risk_usage(ledger,profile):
    latest=None;previous_streak=None;counts=Counter();max_streak=0
    for r in records(ledger):
        d=r["data"];kind=r["kind"]
        if kind in ("NAV","FINAL_SNAPSHOT"):
            s=d["snapshot"];streak=s["loss_streak"]
            require(type(streak) is int and streak>=0,"G4_STREAK_TYPE")
            max_streak=max(max_streak,streak)
            if previous_streak is not None and previous_streak>=profile.streak_limit and streak<profile.streak_limit:
                counts["recovery_below_threshold"]+=1
            previous_streak=streak
            if r["phase"]=="OPEN":latest=(r["event_time"],streak)
        elif kind=="CANDIDATE_DECISION" and d["reason"]=="ENTRY_MODELED":
            require(latest is not None and latest[0]==r["event_time"],"G4_MISSING_ENTRY_RISK_SNAPSHOT")
            pct=D(d["reserved_risk_pct"])
            expected=profile.grade_risk(d["grade"],latest[1])
            require(pct==expected,"G4_RISK_MODE_MISMATCH")
            reduced=latest[1]>=profile.streak_limit
            counts["half_risk_admissions" if reduced else "normal_risk_admissions"]+=1
            counts["checked_admissions"]+=1
            counts["grade_"+d["grade"]+"_risk_"+str(pct)+"pct"]+=1
    return {"counts":dict(counts),"maximum_observed_streak":max_streak}

def run(temp):
    started=time.monotonic();f,protocol=protocol_check()
    output=temp/"algin-g4-results";output.mkdir(mode=0o700)
    auth,profile,costs,limits,capital,home=configuration(ROOT/"F_BASELINE_AUTHORIZATION.json",temp/"algin-g4-metadata.json")
    p=variant(profile)
    data,_=load_development(temp/"algin-g4-data")
    require(data.signatures==f["input_signatures"] and sha(data.signatures)==
            f["preregistration"]["input_signatures_sha256"],"G4_DATA_DRIFT")
    environment={"python":platform.python_version(),"runner_os":os.environ.get("RUNNER_OS"),
                 "runner_arch":os.environ.get("RUNNER_ARCH"),"packages":{k:version(k) for k in ("numpy","pandas","pyarrow","pytest","tzdata")},
                 "requirements_sha256":hashlib.sha256((ROOT/"data_pipeline/requirements.txt").read_bytes()).hexdigest()}
    pre={"trial_id":TRIAL,"protocol_sha256":sha(protocol),"code_sha":os.environ["GITHUB_SHA"],
         "workflow_run_id":os.environ["GITHUB_RUN_ID"],"run_attempt":os.environ["GITHUB_RUN_ATTEMPT"],
         "data_commit":DATA_COMMIT,"input_signatures_sha256":sha(data.signatures),
         "environment_sha256":sha(environment),"base_aggregate_sha256":F_HASH,
         "state":"REGISTERED_BEFORE_TRACE_OR_PERFORMANCE"}
    private_write(output/"registered.json",pre)
    print("G4_REGISTERED "+json.dumps(pre,sort_keys=True),flush=True)
    report,router=run_portfolio(data,output,p,costs,limits,capital,home,protocol["statistics"])
    base=f["models"]["R0_PORTFOLIO"]
    require(report["signal_funnel"]==base["signal_funnel"] and
            report["signal_funnel"]["trace_sha256"]==F_TRACE and
            report["funnel_first_reason"].get("LOSS_STREAK_LOCK",0)==0,"G4_SIGNAL_OR_STREAK_GATE_DRIFT")
    measured=risk_usage(output/"portfolio.jsonl",p)
    require(measured["counts"].get("checked_admissions",0)==report["trade_counts"]["modeled_entries"],
            "G4_RISK_ADMISSION_COUNT")
    projection=public_report(report,f["models"]["SIGNAL_ONLY"])["R0_PORTFOLIO"]
    payload={"schema_version":1,"status":"G4_COMPLETED_DESCRIPTIVE_NOT_ACCEPTANCE",
             "protocol":protocol,"preregistration":pre,"environment":environment,
             "native_rows":f["native_rows"],"baseline_trace_sha256":F_TRACE,"baseline_signals_reproduced":True,
             "baseline_r0":base,"variant_r0":projection,"risk_usage":measured,
             "historical_trials_total_in_new_backtest":5,"historical_trials_this_run":1,
             "validation_or_final_read":False,"broker_calls":False,"news_used":False,
             "historical_costs_verified":False,"historical_margin_verified":False,
             "coverage_and_independence_certified":False,"live_orders_authorized":False,
             "run_telemetry":{"elapsed_seconds":round(time.monotonic()-started,3),
                             "peak_rss_mib":round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024,2)}}
    audit_public(payload);private_write(output/"public_aggregate.json",payload)
    print("G4_COMPLETE "+json.dumps({"sha256":sha(payload),"closed":projection["summary"]["closed"],
          "expectancy_r":projection["summary"]["expectancy_r"],"final_nav":projection["final_nav"],
          "risk_usage":measured},sort_keys=True),flush=True)

def main():
    try:
        require(os.environ.get("GITHUB_ACTIONS")=="true" and os.environ.get("GITHUB_REPOSITORY")=="petabytedesigner/Algin" and
                os.environ.get("GITHUB_REF")==BRANCH and os.environ.get("GITHUB_RUN_ATTEMPT")=="1",
                "G4_ACTIONS_OR_BLIND_RETRY_FORBIDDEN")
        require(not any(os.environ.get(k) for k in ("OANDA_API_TOKEN","OANDA_ACCOUNT_ID","OANDA","DATA_REPO_TOKEN","GH_TOKEN")),
                "G4_CREDENTIAL_ENV")
        os.umask(0o077);run(Path(os.environ["RUNNER_TEMP"]).resolve());return 0
    except Exception as e:
        print("G4_BLOCKED "+safe_code(e),flush=True);return 3

if __name__=="__main__":
    sys.exit(main())
