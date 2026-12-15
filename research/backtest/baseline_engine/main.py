"""F native historical baseline. GitHub Actions only, one approved attempt."""
import hashlib,json,os,sys,time,resource,platform,re
from importlib.metadata import version
from pathlib import Path
from ..data_pipeline.bulk import BRANCH
from ..data_pipeline.full_audit import DATA_COMMIT
from ..data_pipeline.diagnose_pilot import require
from ..data_pipeline.oanda_mba import IngestError
from ..portfolio_engine.ledger import canon
from ..integration_engine.replay import sha
from .authorization import configuration,TRIAL
from .inputs import load_development
from .registry import BaselineRegistry
from .replay import run_portfolio,run_signal_only,public_report

def safe_code(e):
    message=str(e)
    if isinstance(e,IngestError) and re.fullmatch(r"[A-Z0-9_]+",message):return message
    return "BASELINE_UNEXPECTED_"+type(e).__name__.upper()

def private_write(path,obj):
    with path.open("xb") as f:f.write(canon(obj)+b"\n")

def emit_public(payload):
    raw=canon(payload);step=3000;count=(len(raw)+step-1)//step
    digest=hashlib.sha256(raw).hexdigest()
    print("F_PUBLIC_HEADER "+json.dumps({"parts":count,"bytes":len(raw),"sha256":digest},sort_keys=True),flush=True)
    for j in range(count):
        print("F_PUBLIC_PART "+str(j+1)+"/"+str(count)+" "+raw[j*step:(j+1)*step].decode("ascii"),flush=True)
    print("F_PUBLIC_END "+digest,flush=True)

def run(repo,output,auth,metadata):
    t=time.monotonic()
    doc,profile,costs,limits,capital,home=configuration(auth,metadata)
    output.mkdir(mode=0o700)
    data,annual=load_development(repo)
    environment={"python":platform.python_version(),"runner_os":os.environ.get("RUNNER_OS"),
                 "runner_arch":os.environ.get("RUNNER_ARCH"),
                 "packages":{k:version(k) for k in ("numpy","pandas","pyarrow","pytest","tzdata")},
                 "requirements_sha256":hashlib.sha256((Path(__file__).resolve().parents[1]/"data_pipeline/requirements.txt").read_bytes()).hexdigest()}
    prereg={"trial_id":TRIAL,"authorization":doc,"authorization_sha256":sha(doc),"code_sha":os.environ["GITHUB_SHA"],
            "data_commit":DATA_COMMIT,"input_signatures_sha256":sha(data.signatures),"environment_sha256":sha(environment),
            "hypothesis":"MEASURE_FROZEN_V1_R0_AND_SIGNAL_ONLY_WITHOUT_TUNING",
            "workflow_run_id":os.environ["GITHUB_RUN_ID"],"run_attempt":os.environ["GITHUB_RUN_ATTEMPT"]}
    registry=BaselineRegistry(output/"experiment.sqlite")
    registry.register(prereg)
    private_write(output/"preregistered.json",prereg)
    print("F_PREREGISTERED_JSON "+json.dumps({"trial_id":TRIAL,"preregistration_sha256":sha(prereg),
          "registry":registry.audit(),"native_rows":sum(len(s.rows) for s in data.series.values()),
          "input_signatures_sha256":prereg["input_signatures_sha256"]},sort_keys=True),flush=True)
    terminal=False
    try:
        portfolio,router=run_portfolio(data,output,profile,costs,limits,capital,home,doc["statistics"])
        print("F_STAGE PORTFOLIO_LEDGER_AND_STATS_RECONCILED",flush=True)
        diagnostic=run_signal_only(data,output,router,profile,costs,home,doc["statistics"])
        print("F_STAGE SIGNAL_ONLY_AND_COST_SPOT_CHECKS_RECONCILED",flush=True)
        private_write(output/"portfolio_report.json",portfolio);private_write(output/"signal_only_report.json",diagnostic)
        payload={"schema_version":1,"status":"F_DEVELOPMENT_DESCRIPTIVE_BASELINE_NOT_CERTIFICATION",
                 "preregistration":prereg,"environment":environment,"data_source":"OANDA_NATIVE_MBA_M15",
                 "native_rows":sum(len(s.rows) for s in data.series.values()),"annual_coverage":annual,
                 "aggregate_coverage":data.coverage(),"input_signatures":data.signatures,
                 "historical_costs_verified":False,"historical_margin_verified":False,"broker_calls":False,
                 "validation_or_final_read":False,"news_used":False,"live_orders_authorized":False,
                 "coverage_and_independence_certified":False,"cost_stress_run":False,
                 "portfolio_report_private_sha256":sha(portfolio),"signal_only_report_private_sha256":sha(diagnostic),
                 "models":public_report(portfolio,diagnostic)}
        evidence=sha(payload)
        registry.finish(TRIAL,"COMPLETED",evidence_sha256=evidence,note="Development descriptive baseline, no certification")
        terminal=True
        payload["model_evidence_sha256"]=evidence;payload["experiment_registry"]=registry.audit(expected_count=2)
        payload["run_telemetry"]={"elapsed_seconds":round(time.monotonic()-t,3),
                                  "peak_rss_mib":round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024,2)}
        private_write(output/"public_aggregate.json",payload)
        emit_public(payload)
    except Exception as e:
        if not terminal:
            code=safe_code(e)
            registry.finish(TRIAL,"FAILED",evidence_sha256=sha({"failure":code}),note=code)
            print("F_FAILED_REGISTRY_JSON "+json.dumps(registry.audit(),sort_keys=True),flush=True)
        raise
    finally:registry.close()

def main():
    try:
        require(os.environ.get("GITHUB_ACTIONS")=="true" and os.environ.get("GITHUB_REPOSITORY")=="petabytedesigner/Algin" and
                os.environ.get("GITHUB_REF")==BRANCH and os.environ.get("GITHUB_RUN_ATTEMPT")=="1",
                "BASELINE_ACTIONS_OR_BLIND_RETRY_FORBIDDEN")
        require(not any(os.environ.get(k) for k in ("OANDA_API_TOKEN","OANDA_ACCOUNT_ID","OANDA","DATA_REPO_TOKEN","GH_TOKEN")),
                "BASELINE_CREDENTIAL_ENV")
        os.umask(0o077)
        temp=Path(os.environ["RUNNER_TEMP"]).resolve()
        auth=Path(__file__).resolve().parents[1]/"F_BASELINE_AUTHORIZATION.json"
        metadata=temp/"algin-baseline-metadata.json"
        run(temp/"algin-baseline-data",temp/"algin-baseline-results",auth,metadata if metadata.exists() else None)
        return 0
    except Exception as e:
        print("BLOCKED: "+safe_code(e),flush=True);return 3

if __name__=="__main__":
    sys.exit(main())
