"""Offline availability of exact-event FX routes on pinned native M15."""
import json
import os
import sys
from pathlib import Path
import numpy as np
import pyarrow.parquet as pq
from .bulk import BRANCH,scope,CUTOFF,INSTRUMENTS
from .full_audit import DATA_COMMIT,YEARS,verify_provenance
from .full_gap_probe import check_repo,EXPECTED_ROWS,START,END
from .diagnose_pilot import require,read_json
from .oanda_mba import BAR,IngestError,hash_path,parse_time
from .fx_conversion import route

def route_mask(source,target,masks,n):
    out=np.ones(n,dtype=bool)
    for pair,_ in route(source,target):
        require(pair in masks and len(masks[pair])==n,"INVALID_CONVERSION_MASK")
        out &= masks[pair]
    return out

def analyze(masks,home,year_slices):
    n=len(next(iter(masks.values())))
    usd_home=route_mask("USD",home,masks,n)
    records={}
    for pair in INSTRUMENTS:
        base,quote=pair.split("_")
        available=masks[pair]
        pnl=route_mask(quote,home,masks,n)
        margin=route_mask(base,home,masks,n)
        usd_value=route_mask(base,"USD",masks,n)
        costs=usd_value&usd_home
        combined=pnl&margin&costs
        def count(sl):
            mask=available[sl]
            return {"observed_bars":int(mask.sum()),
                    "missing_pnl_conversion":int((mask&~pnl[sl]).sum()),
                    "missing_margin_conversion":int((mask&~margin[sl]).sum()),
                    "missing_cost_conversion":int((mask&~costs[sl]).sum()),
                    "missing_any_required_conversion":int((mask&~combined[sl]).sum())}
        records[pair]={"pnl_route":[x[0] for x in route(quote,home)],
                       "margin_route":[x[0] for x in route(base,home)],
                       "usd_notional_route":[x[0] for x in route(base,"USD")],
                       "total":count(slice(None)),
                       "yearly":{str(y):count(sl) for y,sl in year_slices.items()}}
    return records

def run(repo):
    check_repo(repo)
    slots=int((END-START)/BAR)
    masks={}
    for pair in INSTRUMENTS:
        mask=np.zeros(slots,dtype=bool)
        for year in YEARS:
            root=repo/"snapshots"/"v1"/pair/str(year)
            manifest=read_json(root/"manifest.json")
            require(all(manifest.get(k)==v for k,v in scope(pair,year).items()),"MANIFEST_SCOPE_MISMATCH")
            verify_provenance(manifest["provenance"],pair,year)
            p=root/"M15.parquet"
            require(p.is_file() and not any(x.is_symlink() for x in (p,*p.parents))
                    and hash_path(p)==manifest["granularities"]["M15"]["sha256"],"CONVERSION_INPUT_HASH_MISMATCH")
            for batch in pq.ParquetFile(p).iter_batches(batch_size=65536,columns=["time"]):
                # Arrow native UTC timestamps, grid checked once again.
                for t in batch.column(0).to_pylist():
                    require(START<=t<END and (t-START)%BAR==BAR*0,"CONVERSION_INPUT_GRID")
                    j=int((t-START)/BAR)
                    require(not mask[j],"CONVERSION_INPUT_DUPLICATE")
                    mask[j]=True
        require(int(mask.sum())==EXPECTED_ROWS[pair],"CONVERSION_INPUT_COUNT")
        masks[pair]=mask
    slices={}
    for year in YEARS:
        a=parse_time(f"{year}-01-01T00:00:00Z")
        b=parse_time(CUTOFF if year==2026 else f"{year+1}-01-01T00:00:00Z")
        slices[year]=slice(int((a-START)/BAR),int((b-START)/BAR))
    return {"status":"EXACT_EVENT_CONVERSION_AVAILABILITY_AUDITED","data_commit":DATA_COMMIT,
            "source":"OANDA_PRACTICE_V20_GET","granularity":"M15",
            "accounts":{home:analyze(masks,home,slices) for home in ("USD","EUR")},
            "availability_not_real_broker_conversion_factors":True,"no_stale_or_future_quote_fill":True,
            "no_broker_calls":True,"data_writes":False,"data_certified":False,"backtest_permitted":False}

def main():
    try:
        require(os.environ.get("GITHUB_ACTIONS")=="true" and os.environ.get("GITHUB_REPOSITORY")=="petabytedesigner/Algin"
                and os.environ.get("GITHUB_REF")==BRANCH,"CONVERSION_AUDIT_NOT_AUTHORIZED")
        root=Path(os.environ["RUNNER_TEMP"]).resolve()/"algin-data-conversion-audit"
        print("CONVERSION_COVERAGE_JSON "+json.dumps(run(root),sort_keys=True,separators=(",",":")))
        return 0
    except IngestError as e:
        print("BLOCKED:",str(e));return 3
    except Exception:
        print("BLOCKED: UNEXPECTED_CONVERSION_AUDIT_ERROR");return 3
if __name__=="__main__":
    sys.exit(main())
