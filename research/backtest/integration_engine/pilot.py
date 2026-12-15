"""GitHub Actions-only private end-to-end engineering verification."""
import json,os,sys
from pathlib import Path
from ..data_pipeline.bulk import BRANCH
from ..data_pipeline.diagnose_pilot import require
from ..data_pipeline.oanda_mba import IngestError
from ..data_pipeline.full_audit import DATA_COMMIT
from ..portfolio_engine.ledger import canon
from .inputs import load_pilot,PILOT_START,PILOT_END,PILOT_CUT
from .replay import portfolio_run,signal_only,sha,settings

def write_private(path,obj):
    with path.open("xb") as f:f.write(canon(obj)+b"\n")

def run(repo,output):
    output.mkdir(mode=0o700)
    data=load_pilot(repo)
    profile,costs,limits,capital,home=settings()
    manifest={"purpose":"NATIVE_DEVELOPMENT_ENGINEERING_NOT_PERFORMANCE_TRIAL",
              "code_sha":os.environ["GITHUB_SHA"],"data_commit":DATA_COMMIT,
              "input_signatures_sha256":sha(data.signatures),"scope":[PILOT_START,PILOT_END],
              "prefix_cut":PILOT_CUT,"profile":profile,"costs":costs,"limits":limits,
              "capital":capital,"home":home,"statistics_seed":187,"statistics_draws":100,
              "historical_performance_authorized":False}
    write_private(output/"manifest.json",manifest)
    a,router=portfolio_run(data,output/"full.jsonl",cut=PILOT_CUT)
    b,router2=portfolio_run(data,output/"repeat.jsonl",cut=PILOT_CUT)
    p,_=portfolio_run(data.prefix(PILOT_CUT),output/"prefix.jsonl",cut=PILOT_CUT)
    for key in ("ledger_sha256","ledger_events","trace_sha256","prefix_head","prefix_events",
                "prefix_trace_sha256","report_sha256","spot_checks"):
        require(a[key]==b[key],"INTEGRATION_DETERMINISM_"+key.upper())
    for key in ("prefix_head","prefix_events","prefix_trace_sha256"):
        require(a[key]==p[key],"INTEGRATION_LOOKAHEAD_"+key.upper())
    require(p["trace_sha256"]==a["prefix_trace_sha256"],"INTEGRATION_TRUNCATED_TRACE_HASH")
    diagnostic=signal_only(data,router);repeat_diagnostic=signal_only(data,router2)
    require(diagnostic["report_sha256"]==repeat_diagnostic["report_sha256"],"INTEGRATION_DIAGNOSTIC_DETERMINISM")
    require(a["spot_checks"]>0 and diagnostic["spot_checks"]>0,"INTEGRATION_NO_NATIVE_CLOSED_TRADE_EXERCISED")
    write_private(output/"portfolio_report.json",a["report"])
    write_private(output/"signal_only_report.json",diagnostic["report"])
    # Public output is restricted to engineering counts and fingerprints.
    return {"status":"NATIVE_DEVELOPMENT_INTEGRATION_VERIFIED_NOT_BASELINE",
            "data_commit":DATA_COMMIT,"manifest_sha256":sha(manifest),
            "input_signatures_sha256":sha(data.signatures),"granularity":"M15","source":"OANDA_NATIVE_MBA",
            "start":PILOT_START.isoformat(),"end_exclusive":PILOT_END.isoformat(),
            "prefix_cut":PILOT_CUT.isoformat(),"instrument_count":len(data.series),
            "native_rows":sum(len(s.rows) for s in data.series.values()),
            "warmup_rows":sum(len(s.warmup) for s in data.series.values()),
            "capital_usd_synthetic":10000,"limit_provenance":"SYNTHETIC_TEST",
            "cost_scenario":"SPREAD_ONLY_DIAGNOSTIC","historical_costs_verified":False,
            "portfolio_ledger_events":a["ledger_events"],"portfolio_ledger_sha256":a["ledger_sha256"],
            "prefix_events":a["prefix_events"],"prefix_ledger_sha256":a["prefix_head"],
            "full_trace_sha256":a["trace_sha256"],"prefix_trace_sha256":a["prefix_trace_sha256"],
            "portfolio_report_sha256":a["report_sha256"],"signal_only_report_sha256":diagnostic["report_sha256"],
            "portfolio_raw_spot_checks":a["spot_checks"],"signal_only_raw_spot_checks":diagnostic["spot_checks"],
            "determinism_exact":True,"truncated_input_prefix_exact":True,
            "historical_performance_released":False,"acceptance_certified":False,
            "validation_or_final_read":False,"broker_calls":False,"news_used":False,
            "private_reports_uploaded":False}

def main():
    try:
        require(os.environ.get("GITHUB_ACTIONS")=="true" and os.environ.get("GITHUB_REPOSITORY")=="petabytedesigner/Algin"
                and os.environ.get("GITHUB_REF")==BRANCH,"INTEGRATION_ACTIONS_ONLY")
        require(not any(os.environ.get(k) for k in ("OANDA_API_TOKEN","OANDA_ACCOUNT_ID","OANDA","DATA_REPO_TOKEN","GH_TOKEN")),
                "INTEGRATION_CREDENTIAL_ENV")
        os.umask(0o077)
        temp=Path(os.environ["RUNNER_TEMP"]).resolve()
        result=run(temp/"algin-integration-data",temp/"algin-integration-results")
        print("INTEGRATION_JSON "+json.dumps(result,sort_keys=True,separators=(",",":")))
        return 0
    except IngestError as e:
        # Do not print raw prices, paths, trade results, or arbitrary exception payload.
        import re
        code=str(e)
        print("BLOCKED:",code if re.fullmatch(r"[A-Z0-9_]+",code) else "INTEGRATION_PRIVATE_VALIDATION_FAILURE")
        return 3
    except Exception as e:
        # Unhandled private error is categorized, not dumped with local values.
        print("BLOCKED: INTEGRATION_UNEXPECTED_"+type(e).__name__)
        return 3

if __name__=="__main__":
    sys.exit(main())
