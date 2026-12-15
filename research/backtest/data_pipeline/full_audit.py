"""Offline, pinned archive-wide audit; release only counts and fingerprints."""
import argparse
import hashlib
import json
import os
import subprocess
import sys
from collections import Counter
from datetime import timedelta
from pathlib import Path

import pyarrow.parquet as pq
from .bulk import (BRANCH, CUTOFF, FILES, GRANS, INSTRUMENTS, SOURCE,
                   bounds, validate_shard)
from .diagnose_pilot import require, read_json
from .oanda_mba import IngestError, nominal_week_open, parse_time, canonical_json, bar_for

DATA_COMMIT = "ca330eca1a75fdf4a1ce456cdd197adcfae664f2"
RUNS = {
    "49403732784":"0e3357d597edf9b8f50863f2c4d6fb48285fb9d6",
    "49404535527":"6ca726e9550ecd493aa501babfae05c61771b933",
}
YEARS = tuple(range(2016,2027))
COVERAGE_KEYS = ("requested_slots","received","missing","received_outside_nominal_week",
                 "missing_nominal_week_closed","missing_nominal_week_open",
                 "missing_open_outside_observed_coverage")

def expected_paths():
    return {f"snapshots/v1/{pair}/{year}/{name}" for pair in INSTRUMENTS for year in YEARS for name in FILES}

def verify_tree(repo):
    raw=subprocess.check_output(["git","-C",str(repo),"ls-tree","-rz","HEAD","--","snapshots/v1"],stderr=subprocess.DEVNULL)
    paths=set()
    for line in raw.split(b"\0"):
        if not line:
            continue
        info,path=line.decode("utf-8").split("\t",1)
        mode,typ,oid=info.split(" ")
        require(mode=="100644" and typ=="blob" and path not in paths,"INVALID_ARCHIVE_TREE_ENTRY")
        paths.add(path)
    require(paths==expected_paths(),"ARCHIVE_GRID_MISMATCH")
    return len(paths)

def verify_provenance(prov,pair,year):
    require(RUNS.get(prov["workflow_run_id"])==prov["code_sha"],"UNAPPROVED_ACQUISITION_RUN")
    if prov["kind"]=="VERIFIED_PILOT_REUSE":
        require(pair=="EUR_USD" and year==2019 and prov["workflow_run_id"]=="49403732784","PILOT_PROVENANCE_MISMATCH")
    elif prov["kind"]=="DIRECT_GET":
        require((pair,year)!=("EUR_USD",2019),"PILOT_NOT_REUSED")
    else:
        raise IngestError("UNKNOWN_PROVENANCE_KIND")

class GapLedger:
    """Counts contiguous absent intervals; no inferred prices or tradeability."""
    def __init__(self,start,end,gran):
        self.start,self.end=start,end
        self.step=bar_for(gran)
        self.prev=None
        self.rows=0
        self.result=Counter()
        self.longest=0
        self.hist=Counter()
    def hole(self,lo,hi,boundary):
        require(lo<=hi,"REVERSED_GAP")
        if lo==hi:
            return
        n=int((hi-lo)/self.step)
        require(lo+n*self.step==hi,"OFFGRID_GAP")
        op=0
        for i in range(n):
            op+=nominal_week_open(lo+i*self.step)
        self.result["missing"]+=n
        self.result["missing_nominal_week_open"]+=op
        self.result["missing_nominal_week_closed"]+=n-op
        if boundary:
            self.result["missing_open_outside_observed_coverage"]+=op
        if op:
            self.result["runs_with_nominal_open_missing"]+=1
            self.longest=max(self.longest,op)
            self.hist["1" if op==1 else "2-4" if op<=4 else "5-12" if op<=12 else "13+"]+=1
    def add(self,t):
        require(t is not None and t.utcoffset()==timedelta(0) and self.start<=t<self.end,
                "AUDIT_TIMESTAMP_RANGE")
        if self.prev is None:
            self.hole(self.start,t,True)
        else:
            require(t>self.prev,"CROSS_SHARD_DUPLICATE_OR_REVERSED")
            self.hole(self.prev+self.step,t,False)
        self.result["received_outside_nominal_week"]+=not nominal_week_open(t)
        self.prev=t
        self.rows+=1
    def finish(self):
        self.hole(self.start if self.prev is None else self.prev+self.step,self.end,True)
        self.result["received"]=self.rows
        self.result["requested_slots"]=int((self.end-self.start)/self.step)
        require(self.result["received"]+self.result["missing"]==self.result["requested_slots"],"AUDIT_GRID_COUNT_MISMATCH")
        return {**{k:self.result[k] for k in COVERAGE_KEYS},
                "missing_open_internal":self.result["missing_nominal_week_open"]-self.result["missing_open_outside_observed_coverage"],
                "runs_with_nominal_open_missing":self.result["runs_with_nominal_open_missing"],
                "longest_nominal_open_slots_in_gap":self.longest,
                "gap_run_histogram":{k:self.hist[k] for k in ("1","2-4","5-12","13+")}}

def audit(repo,pair):
    require(pair in INSTRUMENTS,"INVALID_PAIR")
    require(subprocess.check_output(["git","-C",str(repo),"rev-parse","HEAD"],stderr=subprocess.DEVNULL).decode().strip()==DATA_COMMIT,"DATA_COMMIT_MISMATCH")
    count=verify_tree(repo)
    start,end=bounds(2016)[0],CUTOFF
    ledgers={g:GapLedger(parse_time(start,g),parse_time(end,g),g) for g in GRANS}
    totals={g:Counter() for g in GRANS}
    years={}
    groups=Counter()
    statuses=Counter()
    files=hashlib.sha256()
    disk=0
    for year in YEARS:
        root=repo/"snapshots"/"v1"/pair/str(year)
        manifest=validate_shard(root,pair,year)
        verify_provenance(manifest["provenance"],pair,year)
        files.update(canonical_json(manifest))
        statuses[manifest["status"]]+=1
        groups.update(manifest["group_counts"])
        per={}
        for g in GRANS:
            receipt=read_json(root/(g+".receipt.json"))
            cov=receipt["coverage"]["total"]
            totals[g].update({k:cov[k] for k in COVERAGE_KEYS})
            p=root/(g+".parquet")
            disk+=p.stat().st_size
            # Independent walk of time column across all boundaries, no price export.
            for batch in pq.ParquetFile(p).iter_batches(batch_size=65536,columns=["time"]):
                for time in batch.column(0).to_pylist():
                    ledgers[g].add(time)
            per[g]={**{k:cov[k] for k in COVERAGE_KEYS},"rows":manifest["granularities"][g]["rows"],
                    "bytes":p.stat().st_size,"pages":manifest["granularities"][g]["pages"]}
        years[str(year)]={"status":manifest["status"],"coverage":per,"group_counts":manifest["group_counts"]}
    full={}
    for g in GRANS:
        full[g]=ledgers[g].finish()
        for k in COVERAGE_KEYS:
            if k!="missing_open_outside_observed_coverage":
                require(full[g][k]==totals[g][k],"ANNUAL_GLOBAL_COVERAGE_MISMATCH")
        # Annual edge gaps are not automatically global edges; reclassify across the full horizon.
        require(full[g]["missing_open_outside_observed_coverage"]<=totals[g]["missing_open_outside_observed_coverage"],
                "GLOBAL_EDGE_RECONCILIATION_MISMATCH")
    require(sum(statuses.values())==11 and groups["full_group"]+groups["partial_group"]+groups["direct_without_any_m5"]==full["M15"]["received"],"GROUP_TOTAL_MISMATCH")
    return {"schema_version":1,"status":"ARCHIVE_INTEGRITY_VERIFIED_COVERAGE_UNCERTIFIED",
            "source":SOURCE,"data_commit":DATA_COMMIT,"instrument":pair,"years_verified":11,
            "archive_tree_files":count,"parquet_files_verified":22,"parquet_bytes":disk,
            "manifest_fingerprint_sha256":files.hexdigest(),"yearly":years,
            "full_coverage":full,"group_counts":dict(groups),"shard_statuses":dict(statuses),
            "data_certified":False,"backtest_permitted":False,"holiday_and_tradeability_verified":False,
            "oanda_calls":0,"broker_writes":False,"data_writes":False,"synthetic_candles":0}

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--instrument",choices=INSTRUMENTS,required=True)
    a=p.parse_args()
    try:
        require(os.environ.get("GITHUB_ACTIONS")=="true" and os.environ.get("GITHUB_REPOSITORY")=="petabytedesigner/Algin" and os.environ.get("GITHUB_REF")==BRANCH,"AUDIT_RUNNER_NOT_AUTHORIZED")
        require(bool(os.environ.get("RUNNER_TEMP")),"RUNNER_TEMP_MISSING")
        root=Path(os.environ["RUNNER_TEMP"]).resolve()/"algin-data-full-audit"
        require(root.is_dir() and not any(x.is_symlink() for x in (root,*root.parents)),"AUDIT_PATH_INVALID")
        result=audit(root,a.instrument)
        print("ARCHIVE_AUDIT_JSON "+json.dumps(result,sort_keys=True,separators=(",",":")))
        return 0
    except IngestError as e:
        print("BLOCKED:",str(e)); return 3
    except Exception:
        print("BLOCKED: UNEXPECTED_ARCHIVE_AUDIT_ERROR"); return 3
if __name__=="__main__":
    sys.exit(main())
