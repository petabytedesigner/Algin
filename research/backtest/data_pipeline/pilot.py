"""ALGIN research runner, GET-only; private Data destination. No live orders."""
import argparse
import os
import shutil
import sys
from pathlib import Path
from .oanda_mba import (IngestError, acquire, request_page, parse_time, canonical_json,
                        hash_path)
from .aggregate import read_verified, aggregate_m5, compare_direct

PAIR="EUR_USD"
FROM="2019-01-01T00:00:00Z"
TO="2020-01-01T00:00:00Z"
SHARD="20190101T0000Z_20200101T0000Z"

def run(staging, out):
    if (os.environ.get("GITHUB_ACTIONS")!="true"
            or os.environ.get("GITHUB_REPOSITORY")!="petabytedesigner/Algin"
            or os.environ.get("GITHUB_REF")!="refs/heads/research/algin-backtest-v1-2026-12-13"
            or os.environ.get("GITHUB_EVENT_NAME")!="push"
            or os.environ.get("GITHUB_RUN_ATTEMPT")!="1"
            or os.environ.get("OANDA_STORAGE_AUTHORIZED")!="true"
            or os.environ.get("DATA_REPO_PRIVATE_VERIFIED")!="true"):
        raise IngestError("PILOT_NOT_AUTHORIZED")
    runner=Path(os.environ.get("RUNNER_TEMP","")).resolve()
    if (not os.environ.get("RUNNER_TEMP") or staging.resolve()!=runner/"algin-oanda-staging"
            or out.resolve()!=runner/"algin-data-private"/"snapshots"/"pilot"/PAIR/"2019"
            or any(x.is_symlink() for x in (staging,out,*out.parents) if x != runner.parent)):
        raise IngestError("PILOT_PATH_NOT_PRIVATE_TEMP")
    token=os.environ.get("OANDA_API_TOKEN","")
    account=os.environ.get("OANDA_ACCOUNT_ID","")
    if not token or not account:
        raise IngestError("PRACTICE_SECRETS_MISSING")
    if out.exists() or out.is_symlink():
        raise IngestError("SNAPSHOT_IMMUTABLE_EXISTS")
    receipts={}
    paths={}
    tables={}
    for gran in ("M15","M5"):
        start,end=parse_time(FROM,gran),parse_time(TO,gran)
        def fetch(i,a,b):
            return request_page(i,a,b,token=token,account=account,granularity=gran)
        result=acquire(PAIR,start,end,staging,fetch,granularity=gran)
        if result["status"]!="ACQUIRED_UNCERTIFIED":
            raise IngestError("PILOT_NO_DATA_" + gran)
        path=staging/gran/PAIR/SHARD/(PAIR+".parquet")
        tables[gran]=read_verified(path,result)
        receipts[gran]=result
        paths[gran]=path
    derived,coverage=aggregate_m5(tables["M5"],PAIR,"M15")
    comparison=compare_direct(derived,tables["M15"],PAIR,"M15")
    summary={"status":"ACQUIRED_UNCERTIFIED","source":"OANDA_PRACTICE_V20_GET",
             "instrument":PAIR,"from":FROM,"to_exclusive":TO,
             "workflow_run_id":os.environ.get("GITHUB_RUN_ID"),
             "workflow_run_attempt":os.environ.get("GITHUB_RUN_ATTEMPT"),
             "code_sha":os.environ.get("GITHUB_SHA"),
             "python_version":sys.version.split()[0],
             "aggregation":coverage,"comparison":comparison,
             "broker_writes":False,"news_used":False,
             "data_certified":False,"backtest_permitted":False}
    # Only normalized Parquet and evidence. Raw HTTP pages never copied to git.
    out.mkdir(parents=True, mode=0o700, exist_ok=False)
    for gran in ("M15","M5"):
        dest=out/(gran+".parquet")
        shutil.copyfile(paths[gran],dest)
        if hash_path(dest)!=receipts[gran]["parquet"]["sha256"]:
            raise IngestError("SNAPSHOT_COPY_HASH_MISMATCH")
        (out/(gran+".receipt.json")).write_bytes(canonical_json(receipts[gran]))
    (out/"comparison.json").write_bytes(canonical_json(summary))
    print("M15 rows:",tables["M15"].num_rows,"M5 rows:",tables["M5"].num_rows,
          "aggregation:",comparison["status"],"mismatches:",comparison["mismatched_rows"])
    return 0

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--staging",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    try:
        return run(a.staging,a.out)
    except IngestError as e:
        print("BLOCKED:",str(e))
        return 3
    except Exception:
        print("BLOCKED: UNEXPECTED_INTERNAL_ERROR")
        return 3

if __name__=="__main__":
    sys.exit(main())
