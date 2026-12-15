"""Qualification of native pinned 2019 OANDA bid/ask rows for execution inputs.
No signal replays, fills, trades, or P/L on historical data.
"""
import json,os,sys
from pathlib import Path
from .models import Bar,spec
from ..data_pipeline.bulk import BRANCH,scope,validate_gran
from ..data_pipeline.diagnose_pilot import require,read_json
from ..data_pipeline.full_audit import DATA_COMMIT,verify_provenance
from ..data_pipeline.full_gap_probe import check_repo
from ..data_pipeline.oanda_mba import INSTRUMENTS,IngestError

def audit(repo):
    check_repo(repo)
    out={}
    for pair in INSTRUMENTS:
        root=repo/"snapshots"/"v1"/pair/"2019"
        m=read_json(root/"manifest.json")
        require(all(m.get(k)==v for k,v in scope(pair,2019).items()),"EXECUTION_SOURCE_SCOPE")
        verify_provenance(m["provenance"],pair,2019)
        rows,stats=validate_gran(root,pair,2019,"M15")
        require(stats==m["granularities"]["M15"],"EXECUTION_SOURCE_MANIFEST")
        n=0;stress_invalid=0
        for row in rows:
            try:
                b=Bar.from_row(row)
                require(b.opening().phase=="OPEN" and b.closing().phase=="CLOSE","EXECUTION_QUOTE_PHASE")
                stress_invalid+=b.ask.high<b.bid.high or b.ask.low<b.bid.low
            except IngestError as e:
                raise IngestError("EXECUTION_INPUT_"+pair+"_"+str(e)) from None
            n+=1
        require(n==stats["rows"] and n>0,"EXECUTION_SOURCE_ROW_COUNT")
        out[pair]={"rows":n,"sha256":stats["sha256"],"logical_sha256":stats["logical_sha256"],
                   "price_tick":str(spec(pair).tick),"pip":str(spec(pair).pip),
                   "stress_extrema_order_invalid":stress_invalid}
    return {"status":"NATIVE_BID_ASK_EXECUTION_INPUTS_VERIFIED",
            "source":"OANDA_PRACTICE_V20_GET","data_commit":DATA_COMMIT,"year":2019,"granularity":"M15",
            "total_rows":sum(x["rows"] for x in out.values()),"instruments":out,
            "stress_extrema_order_invalid":sum(x["stress_extrema_order_invalid"] for x in out.values()),
            "broker_calls":False,"news_used":False,"performance_results_computed":False,
            "backtest_permitted":False,"historical_tradeability_verified":False}

def main():
    try:
        require(os.environ.get("GITHUB_ACTIONS")=="true" and os.environ.get("GITHUB_REPOSITORY")=="petabytedesigner/Algin"
                and os.environ.get("GITHUB_REF")==BRANCH,"EXECUTION_INPUT_AUDIT_ACTIONS_ONLY")
        require(not any(os.environ.get(k) for k in ("OANDA_API_TOKEN","OANDA_ACCOUNT_ID","OANDA","DATA_REPO_TOKEN","GH_TOKEN")),"EXECUTION_AUDIT_ENV_CREDENTIALS")
        repo=Path(os.environ["RUNNER_TEMP"]).resolve()/"algin-execution-data"
        print("EXECUTION_INPUT_JSON "+json.dumps(audit(repo),sort_keys=True,separators=(",",":")))
        return 0
    except IngestError as e:
        print("BLOCKED:",str(e));return 3
    except Exception as e:
        print("BLOCKED: UNEXPECTED_EXECUTION_INPUT_"+type(e).__name__);return 3
if __name__=="__main__":
    sys.exit(main())
