"""Pinned M15 gap re-query and cross-instrument overlap; no write or repair."""
import argparse
import hashlib
import json
import os
import subprocess
import sys
import time
from bisect import bisect_left
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq
from .bulk import BRANCH, CUTOFF, INSTRUMENTS, scope, validate_gran
from .full_audit import DATA_COMMIT, YEARS, verify_tree, verify_provenance
from .diagnose_pilot import require, read_json
from .oanda_mba import (BAR, IngestError, NY, canonical_json, digest, hash_path,
                        iso, nominal_week_open, parse_page, parse_time, request_page, windows)

SOURCE="OANDA_PRACTICE_V20_GET"
START=parse_time("2016-01-01T00:00:00Z")
END=parse_time(CUTOFF)
# Pinned independently audited totals (runs, all nominal-open absences, edge absences).
EXPECTED={
    "EUR_USD":(53,1818,88),"GBP_USD":(63,1828,88),"USD_JPY":(51,1814,88),
    "AUD_USD":(137,1937,88),"USD_CAD":(75,1839,88),"NZD_USD":(93,1868,88),
    "EUR_JPY":(53,1853,88),"GBP_JPY":(40,1800,88),
}
EXPECTED_ROWS={"EUR_USD":272361,"GBP_USD":272355,"USD_JPY":272381,
               "AUD_USD":272241,"USD_CAD":272365,"NZD_USD":272327,
               "EUR_JPY":272327,"GBP_JPY":272384}

def check_repo(repo):
    require(repo.is_dir() and not any(x.is_symlink() for x in (repo,*repo.parents)),
            "INVALID_PRIVATE_CHECKOUT")
    head=subprocess.check_output(["git","-C",str(repo),"rev-parse","HEAD"],stderr=subprocess.DEVNULL).decode().strip()
    require(head==DATA_COMMIT,"DATA_COMMIT_MISMATCH")
    verify_tree(repo)

def checked_m15(repo,pair):
    rows=[]
    for year in YEARS:
        root=repo/"snapshots"/"v1"/pair/str(year)
        manifest=read_json(root/"manifest.json")
        require(all(manifest.get(k)==v for k,v in scope(pair,year).items()),"MANIFEST_SCOPE_MISMATCH")
        verify_provenance(manifest["provenance"],pair,year)
        part,stats=validate_gran(root,pair,year,"M15")
        require(stats==manifest["granularities"]["M15"],"PINNED_MANIFEST_M15_MISMATCH")
        rows.extend(part)
    require(len(rows)==EXPECTED_ROWS[pair],"ARCHIVE_M15_ROW_COUNT_MISMATCH")
    return rows

def nominal_stamps(lo,hi):
    t=lo
    while t<hi:
        if nominal_week_open(t):
            yield t
        t+=BAR

def gap_plan(stamps,start=START,end=END):
    """Same contiguous missing-interval definition as the independent full audit."""
    require(start<end,"INVALID_GAP_RANGE")
    result=[]
    prev=None
    def add(lo,hi,edge):
        require(lo<=hi and (hi-lo)%BAR==BAR*0,"INVALID_GAP_GRID")
        if lo<hi:
            count=sum(1 for _ in nominal_stamps(lo,hi))
            if count:
                a,b=max(start,lo-BAR),min(end,hi+BAR)
                require(len(list(windows(a,b,granularity="M15")))==1,"GAP_WINDOW_EXCEEDS_BOUND")
                result.append((lo,hi,a,b,count,edge))
    for t in stamps:
        require(start<=t<end and (t-start)%BAR==BAR*0,"INVALID_ARCHIVE_GRID")
        if prev is not None:
            require(t>prev,"DUPLICATE_OR_REVERSED_ARCHIVE")
        add(start if prev is None else prev+BAR,t,prev is None)
        prev=t
    add(start if prev is None else prev+BAR,end,True)
    return result

def compare_window(expected,observed,lo,hi):
    a={r["time"]:r for r in expected}
    b={r["time"]:r for r in observed}
    require(len(a)==len(expected) and len(b)==len(observed),"DUPLICATE_PROBE_ROWS")
    new=b.keys()-a.keys()
    require(all(lo<=t<hi for t in new),"NEW_BAR_OUTSIDE_GAP")
    return {"expected_context_rows":len(a),"returned_rows":len(b),
            "new_nominal_open_rows":sum(nominal_week_open(t) for t in new),
            "new_nominal_closed_rows":sum(not nominal_week_open(t) for t in new),
            "missing_context_rows":len(a.keys()-b.keys()),
            "changed_context_rows":sum(a[t]!=b[t] for t in a.keys()&b.keys())},new

KEYS=("groups","identical_groups","changed_groups","nominal_open_missing_slots",
      "nominal_open_still_absent","nominal_open_edge_slots","expected_context_rows",
      "returned_rows","new_nominal_open_rows","new_nominal_closed_rows",
      "missing_context_rows","changed_context_rows","requests","attempts")

def probe(rows,pair,fetch,*,start=START,end=END,expected=None):
    stamps=[r["time"] for r in rows]
    plan=gap_plan(stamps,start,end)
    planned=(len(plan),sum(x[4] for x in plan),sum(x[4] for x in plan if x[5]))
    require(planned==(EXPECTED[pair] if expected is None else expected),"GAP_SCOPE_MISMATCH")
    totals=Counter()
    yearly=defaultdict(Counter)
    fingerprints=hashlib.sha256()
    for lo,hi,a,b,n,edge in plan:
        expected_rows=rows[bisect_left(stamps,a):bisect_left(stamps,b)]
        raw,attempts=fetch(a,b)
        returned=parse_page(raw,pair,a,b,"M15")
        stats,new=compare_window(expected_rows,returned,lo,hi)
        difference=sum(stats[k] for k in ("new_nominal_open_rows","new_nominal_closed_rows","missing_context_rows","changed_context_rows"))
        totals.update(stats)
        totals.update({"groups":1,"requests":1,"attempts":attempts,
                       "identical_groups":not difference,"changed_groups":bool(difference),
                       "nominal_open_missing_slots":n,"nominal_open_still_absent":n-stats["new_nominal_open_rows"],
                       "nominal_open_edge_slots":n if edge else 0})
        for t in nominal_stamps(lo,hi):
            y=yearly[str(t.year)]
            y["nominal_open_missing_slots"]+=1
            y["nominal_open_still_absent"]+=t not in new
            y["new_nominal_open_rows"]+=t in new
        fingerprints.update(canonical_json({"from":iso(a),"to_exclusive":iso(b),
                                            "raw_response_sha256":digest(raw),"stats":stats}))
    require(totals["groups"]==planned[0] and totals["nominal_open_missing_slots"]==planned[1]
            and totals["nominal_open_edge_slots"]==planned[2],"GAP_PROBE_RECONCILIATION_MISMATCH")
    return {"source":SOURCE,"data_commit":DATA_COMMIT,"instrument":pair,
            "status":"ALL_GAPS_REPRODUCED_AT_SOURCE" if not totals["changed_groups"] else "SOURCE_DIFFERENCES_REVIEW_REQUIRED",
            "counts":{k:totals[k] for k in KEYS},
            "by_utc_year":{y:{k:c[k] for k in ("nominal_open_missing_slots","nominal_open_still_absent","new_nominal_open_rows")} for y,c in sorted(yearly.items())},
            "query_receipt_fingerprint_sha256":fingerprints.hexdigest(),
            "data_writes":False,"broker_writes":False,"news_used":False,
            "holiday_and_tradeability_verified":False,"data_certified":False,"backtest_permitted":False}

def overlap_counts(masks,nominal):
    require(masks.ndim==2 and nominal.ndim==1 and masks.shape[1]==len(nominal),"OVERLAP_SHAPE_MISMATCH")
    missing=(~masks)&nominal[None,:]
    n=missing.sum(axis=0)
    counts=np.bincount(n[nominal],minlength=masks.shape[0]+1)
    return n,counts

def cross_market(repo):
    slots=int((END-START)/BAR)
    masks=np.zeros((len(INSTRUMENTS),slots),dtype=bool)
    nominal=np.fromiter((nominal_week_open(START+i*BAR) for i in range(slots)),dtype=bool,count=slots)
    for i,pair in enumerate(INSTRUMENTS):
        for year in YEARS:
            root=repo/"snapshots"/"v1"/pair/str(year)
            manifest=read_json(root/"manifest.json")
            require(all(manifest.get(k)==v for k,v in scope(pair,year).items()),"MANIFEST_SCOPE_MISMATCH")
            verify_provenance(manifest["provenance"],pair,year)
            p=root/"M15.parquet"
            require(p.is_file() and not any(x.is_symlink() for x in (p,*p.parents))
                    and hash_path(p)==manifest["granularities"]["M15"]["sha256"],"OVERLAP_FILE_HASH_MISMATCH")
            for batch in pq.ParquetFile(p).iter_batches(batch_size=65536,columns=["time"]):
                for t in batch.column(0).to_pylist():
                    require(START<=t<END and (t-START)%BAR==BAR*0,"OVERLAP_OFFGRID")
                    j=int((t-START)/BAR)
                    require(not masks[i,j],"OVERLAP_DUPLICATE")
                    masks[i,j]=True
        require(int(masks[i].sum())==EXPECTED_ROWS[pair] and int((~masks[i]&nominal).sum())==EXPECTED[pair][1],"OVERLAP_AUDIT_COUNT_MISMATCH")
    n,counts=overlap_counts(masks,nominal)
    require(sum(k*int(counts[k]) for k in range(9))==sum(v[1] for v in EXPECTED.values()),"OVERLAP_TOTAL_MISMATCH")
    years=defaultdict(Counter)
    md=Counter()
    for j in np.flatnonzero(n):
        t=START+int(j)*BAR
        k=int(n[j])
        years[str(t.year)][str(k)]+=1
        if k==len(INSTRUMENTS):
            md[t.astimezone(NY).strftime("%m-%d")]+=1
    return {"status":"CROSS_MARKET_NOMINAL_OVERLAP_VERIFIED","source":SOURCE,
            "data_commit":DATA_COMMIT,"pairs":len(INSTRUMENTS),"nominal_slots":int(nominal.sum()),
            "slots_by_missing_instrument_count":{str(k):int(counts[k]) for k in range(9)},
            "missing_pair_slots":sum(k*int(counts[k]) for k in range(9)),
            "missing_slots_by_utc_year_and_instrument_count":{y:dict(sorted(c.items())) for y,c in sorted(years.items())},
            "all_pair_missing_slots_by_ny_month_day_top15":dict(md.most_common(15)),
            "synchronized_absence_is_not_proof_of_closure":True,
            "holiday_and_tradeability_verified":False,"data_certified":False,
            "backtest_permitted":False,"oanda_calls":0,"data_writes":False,"broker_writes":False,"news_used":False}

def main():
    p=argparse.ArgumentParser()
    g=p.add_mutually_exclusive_group(required=True)
    g.add_argument("--instrument",choices=INSTRUMENTS)
    g.add_argument("--overlap",action="store_true")
    a=p.parse_args()
    try:
        require(os.environ.get("GITHUB_ACTIONS")=="true" and os.environ.get("GITHUB_REPOSITORY")=="petabytedesigner/Algin"
                and os.environ.get("GITHUB_REF")==BRANCH and os.environ.get("GITHUB_RUN_ATTEMPT")=="1","GAP_PROBE_NOT_AUTHORIZED")
        repo=Path(os.environ["RUNNER_TEMP"]).resolve()/"algin-data-full-gap-probe"
        check_repo(repo)
        if a.overlap:
            result=cross_market(repo)
            prefix="MARKET_OVERLAP_JSON "
        else:
            token=os.environ.get("OANDA_API_TOKEN","")
            account=os.environ.get("OANDA_ACCOUNT_ID","")
            require(token and account,"PRACTICE_SECRETS_MISSING")
            rows=checked_m15(repo,a.instrument)
            def fetch(lo,hi):
                # Two paced runners, each opening at most about 0.8 connections/s before latency.
                time.sleep(1.25)
                return request_page(a.instrument,lo,hi,token=token,account=account,granularity="M15",
                                    sleep=lambda seconds:time.sleep(max(1.25,seconds)))
            result=probe(rows,a.instrument,fetch)
            prefix="FULL_GAP_PROBE_JSON "
        print(prefix+json.dumps(result,sort_keys=True,separators=(",",":")))
        return 0
    except IngestError as e:
        print("BLOCKED:",str(e)); return 3
    except Exception:
        print("BLOCKED: UNEXPECTED_FULL_GAP_PROBE_ERROR"); return 3
if __name__=="__main__":
    sys.exit(main())
