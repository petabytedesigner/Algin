"""Read-only recheck of the single audited EUR_JPY 2021 orphan M5 group."""
import json
import os
import sys
from collections import defaultdict
from datetime import timedelta
from pathlib import Path
from .bulk import BRANCH, validate_shard, bounds
from .full_audit import DATA_COMMIT
from .diagnose_pilot import require, read_json, observed_fields
from .aggregate import read_verified, FIELDS
from .oanda_mba import IngestError, request_page, parse_page, parse_time

PAIR="EUR_JPY"
YEAR=2021

def detect(m5,m15):
    groups=defaultdict(list)
    for r in m5:
        t=r["time"]
        groups[t.replace(minute=(t.minute//15)*15)].append(r)
    d={r["time"]:r for r in m15}
    return sorted(set(groups)-set(d)),groups

def diff(old,new):
    a={r["time"]:r for r in old}
    b={r["time"]:r for r in new}
    return {"stored_rows":len(a),"returned_rows":len(b),"new_rows":len(b.keys()-a.keys()),
            "missing_rows":len(a.keys()-b.keys()),"changed_rows":sum(a[t]!=b[t] for t in a.keys()&b.keys())}

def probe(m5,m15,fetch):
    orphan,groups=detect(m5,m15)
    require(len(orphan)==1,"ORPHAN_SCOPE_CHANGED")
    t=orphan[0]
    a=max(t-timedelta(minutes=15),parse_time(bounds(YEAR)[0],"M15"))
    b=min(t+timedelta(minutes=30),parse_time(bounds(YEAR)[1],"M15"))
    result={"source":"OANDA_PRACTICE_V20_GET","instrument":PAIR,"year":YEAR,
            "data_commit":DATA_COMMIT,"orphan_stored_m5_rows":len(groups[t]),
            "requests":2,"data_writes":False,"broker_writes":False,"data_certified":False,
            "backtest_permitted":False}
    queried={}
    for g,rows in (("M15",m15),("M5",m5)):
        r,attempt=fetch(g,a,b)
        queried[g]=parse_page(r,PAIR,a,b,g)
        result[g]={**diff([row for row in rows if a<=row["time"]<b],queried[g]),"attempts":attempt}
    children=[r for r in queried["M5"] if t<=r["time"]<t+timedelta(minutes=15)]
    direct=[r for r in queried["M15"] if r["time"]==t]
    result["orphan_requery_m5_rows"]=len(children)
    result["orphan_requery_m15_rows"]=len(direct)
    result["orphan_requery_observed_equal"]=bool(children and direct and all(observed_fields(children)[f]==direct[0][f] for f in FIELDS))
    if all(result[g][k]==0 for g in ("M15","M5") for k in ("new_rows","missing_rows","changed_rows")):
        result["status"]="ORPHAN_REPRODUCED_AT_SOURCE"
    elif direct and children and result["orphan_requery_observed_equal"]:
        result["status"]="OANDA_REQUERY_RETURNED_MATCHING_M15_REVIEW_REQUIRED"
    else:
        result["status"]="OANDA_REQUERY_CHANGED_REVIEW_REQUIRED"
    return result

def main():
    try:
        require(os.environ.get("GITHUB_ACTIONS")=="true" and os.environ.get("GITHUB_REPOSITORY")=="petabytedesigner/Algin" and os.environ.get("GITHUB_REF")==BRANCH and os.environ.get("GITHUB_RUN_ATTEMPT")=="1" and os.environ.get("DATA_REVISION")==DATA_COMMIT,"PROBE_NOT_AUTHORIZED")
        repo=Path(os.environ["RUNNER_TEMP"]).resolve()/"algin-data-orphan-probe"
        root=repo/"snapshots"/"v1"/PAIR/str(YEAR)
        manifest=validate_shard(root,PAIR,YEAR)
        require(manifest["group_counts"]["m5_group_without_direct_m15"]==1 and manifest["status"]=="SOURCE_DISCREPANCY","ORPHAN_SCOPE_CHANGED")
        tables={g:read_verified(root/(g+".parquet"),read_json(root/(g+".receipt.json"))).to_pylist() for g in ("M5","M15")}
        token=os.environ.get("OANDA_API_TOKEN","")
        account=os.environ.get("OANDA_ACCOUNT_ID","")
        result=probe(tables["M5"],tables["M15"],lambda g,a,b:request_page(PAIR,a,b,token=token,account=account,granularity=g))
        print("ORPHAN_PROBE_JSON "+json.dumps(result,sort_keys=True,separators=(",",":")))
        return 0
    except IngestError as e:
        print("BLOCKED:",str(e)); return 3
    except Exception:
        print("BLOCKED: UNEXPECTED_ORPHAN_PROBE_ERROR"); return 3
if __name__=="__main__":
    sys.exit(main())
