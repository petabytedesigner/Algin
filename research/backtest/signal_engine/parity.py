"""Audited quarter-by-quarter parity on one frozen development-year, 2019 EUR_USD."""
from collections import Counter
from dataclasses import asdict,fields
from datetime import datetime,timezone
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import time
import pandas as pd
from .engine import PIN,WINDOW,ReferenceEngine,FastEngine
from ..data_pipeline.bulk import BRANCH,scope,validate_gran
from ..data_pipeline.diagnose_pilot import require,read_json
from ..data_pipeline.full_audit import DATA_COMMIT,verify_provenance
from ..data_pipeline.full_gap_probe import check_repo
from ..data_pipeline.oanda_mba import IngestError,iso

PAIR="EUR_USD"
YEAR=2019
QUARTERS={1:(1,4),2:(4,7),3:(7,10),4:(10,13)}

def load_quarter(repo,quarter):
    check_repo(repo)
    blocks=[]
    signatures={}
    for year in (2018,2019):
        root=repo/"snapshots"/"v1"/PAIR/str(year)
        manifest=read_json(root/"manifest.json")
        require(all(manifest.get(k)==v for k,v in scope(PAIR,year).items()),"MANIFEST_SCOPE_MISMATCH")
        verify_provenance(manifest["provenance"],PAIR,year)
        rows,stats=validate_gran(root,PAIR,year,"M15")
        require(stats==manifest["granularities"]["M15"],"MANIFEST_M15_MISMATCH")
        signatures[str(year)]={"rows":stats["rows"],"sha256":stats["sha256"],
                               "logical_sha256":stats["logical_sha256"]}
        blocks.append(pd.DataFrame.from_records(rows,columns=["time","complete","mid_open","mid_high","mid_low","mid_close"]))
    frame=pd.concat(blocks,ignore_index=True)
    require(frame["time"].is_monotonic_increasing and frame["time"].is_unique,"M15_CROSS_YEAR_ORDER")
    first,after=QUARTERS[quarter]
    start=pd.Timestamp(datetime(YEAR,first,1,tzinfo=timezone.utc))
    end=pd.Timestamp(datetime(YEAR+(after==13),1 if after==13 else after,1,tzinfo=timezone.utc))
    a,b=(int(frame["time"].searchsorted(t,side="left")) for t in (start,end))
    require(a>=WINDOW-1 and b>a,"DEVELOPMENT_QUARTER_INCOMPLETE")
    segment=frame.iloc[a-WINDOW+1:b]
    require(len(segment)==b-a+WINDOW-1,"WINDOW_WARMUP_COUNT")
    candles=[{"time":iso(r.time.to_pydatetime()),"complete":bool(r.complete),
              "open":r.mid_open,"high":r.mid_high,"low":r.mid_low,"close":r.mid_close}
             for r in segment.itertuples(index=False)]
    return candles,b-a,signatures,start.isoformat(),end.isoformat()

def encoded(trace):
    return (json.dumps(asdict(trace),sort_keys=True,separators=(",",":"),ensure_ascii=True,allow_nan=False)+"\n").encode("ascii")
    
def trace_difference(a,b):
    for field in fields(a):
        if getattr(a,field.name)!=getattr(b,field.name):
            return field.name
    return "SERIALIZED_FLOAT_OR_TYPE_MISMATCH"

def run_quarter(repo,quarter):
    candles,expected,signatures,start,end=load_quarter(repo,quarter)
    first=WINDOW-1
    t=time.perf_counter(); ref=ReferenceEngine(PAIR,candles); ref_time=time.perf_counter()-t
    t=time.perf_counter(); fast=FastEngine(PAIR,candles); fast_time=time.perf_counter()-t
    refhash=hashlib.sha256(); fasthash=hashlib.sha256(); prefixhash=hashlib.sha256()
    scan=Counter(); funnel={d:Counter() for d in ("LONG","SHORT")}
    grades=Counter(); scored=Counter(); setup_ids=set(); duplicate=0
    selected=Counter(); compared=0
    cut=first+expected//2
    for i in range(first,len(candles)):
        t=time.perf_counter(); a=ref.at(i); ref_time+=time.perf_counter()-t
        t=time.perf_counter(); b=fast.at(i); fast_time+=time.perf_counter()-t
        ra,rb=encoded(a),encoded(b)
        if ra!=rb:
            raise IngestError("PARITY_MISMATCH_QUARTER_"+str(quarter)+"_BAR_"+str(i-first)+"_"+trace_difference(a,b))
        refhash.update(ra);fasthash.update(rb)
        if i<cut:
            prefixhash.update(rb)
        compared+=1
        scan[a.scan_reason or "DIRECTIONAL_EVALUATION"]+=1
        for d in a.directions:
            funnel[d.direction][d.reason_code]+=1
            if d.grade is not None:
                scored[d.grade]+=1
            if d.signal is not None:
                grades[d.grade]+=1
        if a.selected_direction is not None:
            chosen=next(d for d in a.directions if d.direction==a.selected_direction)
            selected[chosen.direction+"_"+chosen.grade]+=1
            ident=chosen.signal["setup_id"]
            duplicate+=ident in setup_ids
            setup_ids.add(ident)
    require(compared==expected and sum(scan.values())==expected and all(sum(x.values())==expected for x in funnel.values()),"PARITY_COUNT_MISMATCH")
    # Entire prefix run is rebuilt without later candles: only prefix hash may match.
    prefix=FastEngine(PAIR,candles[:cut])
    pref=hashlib.sha256()
    for i in range(first,cut):
        pref.update(encoded(prefix.at(i)))
    require(pref.hexdigest()==prefixhash.hexdigest(),"LOOKAHEAD_PREFIX_MISMATCH")
    fresh=FastEngine(PAIR,candles)
    replay=hashlib.sha256()
    for i in range(first,len(candles)):
        replay.update(encoded(fresh.at(i)))
    require(replay.hexdigest()==fasthash.hexdigest(),"DETERMINISM_MISMATCH")
    require(refhash.hexdigest()==fasthash.hexdigest(),"PARITY_DIGEST_MISMATCH")
    return {"status":"EXACT_SIGNAL_AND_TRACE_PARITY","instrument":PAIR,"year":YEAR,"quarter":quarter,
            "from_utc":start,"to_exclusive_utc":end,"source":"OANDA_PRACTICE_V20_GET",
            "data_commit":DATA_COMMIT,"operational_commit":PIN,"file_signatures":signatures,
            "warmup_bars":first,"bars_compared":compared,"direction_records":compared*2,"mismatches":0,
            "scan_funnel":dict(scan),"direction_funnel":{k:dict(v) for k,v in funnel.items()},
            "all_evaluated_grades":dict(scored),"observed_grades":dict(grades),
            "selected_by_direction_grade":dict(selected),"selected_signals":sum(selected.values()),
            "duplicate_selected_setup_ids_within_quarter":duplicate,
            "reference_trace_sha256":refhash.hexdigest(),"fast_trace_sha256":fasthash.hexdigest(),
            "prefix_bars_checked":cut-first,"prefix_sha256":pref.hexdigest(),
            "prefix_pass":True,"determinism_pass":True,
            "reference_seconds":round(ref_time,6),"fast_seconds":round(fast_time,6),
            "engine_speedup":round(ref_time/max(fast_time,1e-12),3),
            "fast_full_strategy_calls":fast.source_full_calls,
            "portfolio_and_execution_not_evaluated":True,"broker_calls":False,"news_used":False,
            "performance_results_computed":False,"backtest_permitted":False}

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--quarter",type=int,choices=tuple(QUARTERS),required=True)
    a=p.parse_args()
    try:
        require(os.environ.get("GITHUB_ACTIONS")=="true" and os.environ.get("GITHUB_REPOSITORY")=="petabytedesigner/Algin"
                and os.environ.get("GITHUB_REF")==BRANCH,"PARITY_GITHUB_ACTIONS_ONLY")
        require(not any(os.environ.get(k) for k in ("OANDA_API_TOKEN","OANDA_ACCOUNT_ID","OANDA","DATA_REPO_TOKEN","GH_TOKEN")),"PARITY_ENV_CONTAINS_CREDENTIALS")
        repo=Path(os.environ["RUNNER_TEMP"]).resolve()/"algin-signal-data"
        result=run_quarter(repo,a.quarter)
        print("SIGNAL_PARITY_JSON "+json.dumps(result,sort_keys=True,separators=(",",":"),allow_nan=False))
        return 0
    except IngestError as e:
        print("BLOCKED:",str(e));return 3
    except Exception as e:
        # Public logs contain no raw data values or private paths.
        print("BLOCKED: UNEXPECTED_SIGNAL_PARITY_"+type(e).__name__);return 3

if __name__=="__main__":
    sys.exit(main())
