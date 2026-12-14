"""Bounded GET-only cross-check of previously observed gaps; no dataset writes."""
from collections import Counter
from pathlib import Path
import argparse
import json
import os
import sys
from .diagnose_pilot import (PAIR, FROM, TO, STEP5, STEP15, restore, require)
from .oanda_mba import (IngestError, parse_time, nominal_week_open, request_page,
                       parse_page, NY)

PIN_COMMIT="7064daa50e914f731c70a02a097b8eb0ff86b875"

def gap_runs(rows,start,end):
    seen={r["time"] for r in rows}
    out=[]
    lo=None
    t=start
    while t<end:
        missing=nominal_week_open(t) and t not in seen
        if missing and lo is None:
            lo=t
        if not missing and lo is not None:
            out.append((lo,t))
            lo=None
        t+=STEP15
    if lo is not None:
        out.append((lo,end))
    return out

def partial_samples(m5,m15):
    source={r["time"] for r in m5}
    months={}
    for r in m15:
        t=r["time"]
        n=sum(t+i*STEP5 in source for i in range(3))
        if 0<n<3:
            months.setdefault(t.strftime("%Y-%m"),t)
    return list(months.values())

def recheck_rows(archived,lo,hi,fetched):
    expected={x["time"]:x for x in archived if lo<=x["time"]<hi}
    observed={x["time"]:x for x in fetched}
    require(len(observed)==len(fetched),"PROBE_DUPLICATES")
    return {"expected_rows":len(expected),"returned_rows":len(observed),
            "missing_from_reprobe":len(expected.keys()-observed.keys()),
            "new_in_reprobe":len(observed.keys()-expected.keys()),
            "changed_overlap":sum(expected[t]!=observed[t] for t in expected.keys()&observed.keys())}

def run(shard,commit,fetch):
    require(commit==PIN_COMMIT,"DATA_COMMIT_NOT_PINNED")
    _,m15,_=restore(shard,"M15")
    _,m5,_=restore(shard,"M5")
    start,end=parse_time(FROM,"M15"),parse_time(TO,"M15")
    runs=gap_runs(m15,start,end)
    samples=partial_samples(m5,m15)
    require(len(runs)==13 and len(samples)<=12 and len(samples)>0,"PROBE_SCOPE_CHANGED")
    cases=[("M15_GAP","M15",max(start,a-STEP15),min(end,b+STEP15)) for a,b in runs]
    cases.extend(("M5_PARTIAL_SAMPLE","M5",t,t+STEP15) for t in samples)
    require(len(cases)<=25,"PROBE_LIMIT")
    daily=Counter()
    for a,b in runs:
        t=a
        while t<b:
            daily[t.astimezone(NY).strftime("%Y-%m-%d")]+=1
            t+=STEP15
    by_kind={}
    total_calls=0
    for kind,gran,lo,hi in cases:
        rows,attempts=fetch(gran,lo,hi)
        stats=recheck_rows(m15 if gran=="M15" else m5,lo,hi,rows)
        diff=sum(stats[k] for k in ("missing_from_reprobe","new_in_reprobe","changed_overlap"))
        a=by_kind.setdefault(kind,Counter())
        a.update(stats)
        a["windows"]+=1
        a["identical_windows"]+=not diff
        a["changed_windows"]+=bool(diff)
        a["attempts"]+=attempts
        total_calls+=1
    status="REPROBE_MATCHED" if all(v["changed_windows"]==0 for v in by_kind.values()) else "REPROBE_DIFFERENCES"
    return {"status":status,"data_commit":commit,"windows":total_calls,
            "m15_nominal_open_missing_slots_by_ny_date":dict(sorted(daily.items())),
            "by_kind":{k:dict(v) for k,v in sorted(by_kind.items())},
            "data_certified":False,"backtest_permitted":False,"broker_writes":False,
            "snapshot_writes":False,"holiday_and_tradeability_verified":False}

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--snapshot",type=Path,required=True)
    p.add_argument("--data-commit",required=True)
    args=p.parse_args()
    try:
        require(os.environ.get("GITHUB_ACTIONS")=="true" and
                os.environ.get("GITHUB_REPOSITORY")=="petabytedesigner/Algin" and
                os.environ.get("GITHUB_REF")=="refs/heads/research/algin-backtest-v1-2026-12-13" and
                os.environ.get("GITHUB_RUN_ATTEMPT")=="1","PROBE_NOT_AUTHORIZED")
        root=Path(os.environ["RUNNER_TEMP"]).resolve()
        expected=root/"algin-data-gap-probe/snapshots/pilot/EUR_USD/2019"
        require(args.snapshot.resolve()==expected and not any(x.is_symlink() for x in (args.snapshot,*args.snapshot.parents)),
                "INVALID_PRIVATE_SNAPSHOT_PATH")
        token=os.environ.get("OANDA_API_TOKEN","")
        account=os.environ.get("OANDA_ACCOUNT_ID","")
        require(token and account,"PRACTICE_SECRETS_MISSING")
        def fetch(gran,lo,hi):
            raw,attempts=request_page(PAIR,lo,hi,token=token,account=account,granularity=gran)
            return parse_page(raw,PAIR,lo,hi,gran),attempts
        result=run(args.snapshot,args.data_commit,fetch)
        print("GAP_REPROBE_JSON "+json.dumps(result,sort_keys=True,separators=(",",":")))
        return 0 if result["status"]=="REPROBE_MATCHED" else 3
    except IngestError as e:
        print("BLOCKED:",str(e))
        return 3
    except Exception:
        print("BLOCKED: UNEXPECTED_PROBE_ERROR")
        return 3

if __name__=="__main__":
    sys.exit(main())
