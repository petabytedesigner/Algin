"""Immutable yearly OANDA-only shards, resumable across GitHub Actions runs."""
import argparse
import json
import os
import re
import shutil
import sys
from pathlib import Path
from urllib.request import Request, ProxyHandler, build_opener
from urllib.parse import urlencode, urlsplit, urljoin
from urllib.error import HTTPError
from .oanda_mba import (INSTRUMENTS, ENDPOINT, MAX_RESPONSE_BYTES, MAX_SLOTS, MAX_ATTEMPTS,
    NoRedirect, IngestError, acquire, request_page, parse_time, canonical_json,
    coverage, windows, hash_path, load_json)
from .aggregate import read_verified, checked_rows
from .diagnose_pilot import categorize_groups, restore, require, read_json

SOURCE = "OANDA_PRACTICE_V20_GET"
BRANCH = "refs/heads/research/algin-backtest-v1-2026-12-13"
CUTOFF = "2026-12-14T00:00:00Z"
GRANS = ("M15", "M5")
PILOT_COMMIT = "7064daa50e914f731c70a02a097b8eb0ff86b875"
FILES = {"manifest.json", "M5.parquet", "M15.parquet", "M5.receipt.json", "M15.receipt.json"}

def bounds(year):
    require(type(year) is int and 2016 <= year <= 2026, "INVALID_YEAR")
    return f"{year}-01-01T00:00:00Z", CUTOFF if year == 2026 else f"{year+1}-01-01T00:00:00Z"

def scope(pair, year):
    require(pair in INSTRUMENTS, "INVALID_INSTRUMENT")
    lo, hi = bounds(year)
    return {"source":SOURCE,"instrument":pair,"year":year,"from":lo,"to_exclusive":hi,
            "price":"MBA","smooth":False,"broker_writes":False,"news_used":False,
            "data_certified":False,"backtest_permitted":False}

def file_guard(path):
    require(path.is_file() and not any(p.is_symlink() for p in (path,*path.parents)),
            "INVALID_PRIVATE_FILE")

def validate_gran(root, pair, year, gran):
    lo,hi = bounds(year)
    a,b = parse_time(lo,gran),parse_time(hi,gran)
    rp,pp = root/(gran+".receipt.json"), root/(gran+".parquet")
    file_guard(rp); file_guard(pp)
    r=read_json(rp)
    expected={"source":SOURCE,"instrument":pair,"granularity":gran,"price":"MBA",
              "from":lo,"to_exclusive":hi,"schema_version":1,"news_used":False,
              "broker_writes":False,"data_certified":False,"backtest_permitted":False,
              "broker_tradeability_verified":False,"max_window_slots":MAX_SLOTS}
    require(all(r.get(k)==v for k,v in expected.items()),"RECEIPT_SCOPE_MISMATCH")
    require(pp.stat().st_size==r["parquet"]["bytes"],"PARQUET_SIZE_MISMATCH")
    t=read_verified(pp,r)
    rows=checked_rows(t,gran,pair,5 if gran=="M5" else 15)
    require(r["status"]==("ACQUIRED_UNCERTIFIED" if rows else "NO_DATA"),"RECEIPT_STATUS_MISMATCH")
    require(coverage(rows,a,b,gran)==r["coverage"],"COVERAGE_RECEIPT_MISMATCH")
    spans=list(windows(a,b,MAX_SLOTS,gran))
    require(len(r["pages"])==len(spans) and r["pages_fetched"]+r["pages_reused"]==len(spans),"PAGE_COUNT_MISMATCH")
    pos=0
    for p,(start,end) in zip(r["pages"],spans):
        require(p["source"]==SOURCE and p["instrument"]==pair and p["granularity"]==gran
                and p["price"]=="MBA" and p["smooth"] is False and p["include_first"] is True
                and p["units"]==1 and p["schema_version"]==1
                and parse_time(p["from"],gran)==start and parse_time(p["to_exclusive"],gran)==end
                and re.fullmatch(r"[0-9a-f]{64}",p["sha256"])
                and type(p["bytes"]) is int and 0<p["bytes"]<=MAX_RESPONSE_BYTES
                and type(p["rows"]) is int and p["rows"]>=0
                and type(p["attempts"]) is int and 1<=p["attempts"]<=MAX_ATTEMPTS,"PAGE_METADATA_MISMATCH")
        prev=pos
        while pos<len(rows) and rows[pos]["time"]<end:
            require(rows[pos]["time"]>=start,"ROW_OUTSIDE_PAGE")
            pos+=1
        require(pos-prev==p["rows"],"PAGE_ROW_COUNT_MISMATCH")
    require(pos==len(rows),"PAGE_ROW_TOTAL_MISMATCH")
    return rows,{"rows":len(rows),"pages":len(spans),"bytes":pp.stat().st_size,
                 "sha256":r["parquet"]["sha256"],"logical_sha256":r["parquet"]["logical_sha256"],
                 "receipt_sha256":hash_path(rp),"status":r["status"],
                 "missing_nominal_open":r["coverage"]["total"]["missing_nominal_week_open"],
                 "missing_outside_observed":r["coverage"]["total"]["missing_open_outside_observed_coverage"]}

def inspect(root,pair,year):
    rows,stats={},{}
    for gran in GRANS:
        rows[gran],stats[gran]=validate_gran(root,pair,year,gran)
    groups=categorize_groups(rows["M5"],rows["M15"])["counts"]
    mismatch=groups["full_mismatch"]+groups["partial_observed_mismatch"]+groups["m5_group_without_direct_m15"]+groups["direct_without_any_m5"]
    status="NO_DATA" if not rows["M5"] and not rows["M15"] else ("SOURCE_DISCREPANCY" if mismatch else "OBSERVED_PARITY_COVERAGE_UNCERTIFIED")
    return {**scope(pair,year),"schema_version":1,"status":status,"granularities":stats,
            "group_counts":groups,"synthetic_candles":0,"holiday_and_tradeability_verified":False,
            "raw_page_hashes_recomputed_on_restore":False}

def validate_shard(root,pair,year):
    require(root.is_dir() and not any(p.is_symlink() for p in (root,*root.parents))
            and {p.name for p in root.iterdir()}==FILES,"SHARD_INCOMPLETE_OR_UNEXPECTED")
    file_guard(root/"manifest.json")
    saved=read_json(root/"manifest.json")
    computed=inspect(root,pair,year)
    require(set(saved)==set(computed)|{"provenance"} and all(saved[k]==v for k,v in computed.items()),
            "MANIFEST_MISMATCH")
    prov=saved["provenance"]
    require(isinstance(prov,dict) and set(prov)=={"kind","code_sha","workflow_run_id","pilot_data_commit"}
            and re.fullmatch(r"[0-9a-f]{40}",prov["code_sha"]) and re.fullmatch(r"[0-9]+",prov["workflow_run_id"])
            and ((prov["kind"]=="DIRECT_GET" and prov["pilot_data_commit"] is None) or
            (prov["kind"]=="VERIFIED_PILOT_REUSE" and pair=="EUR_USD" and year==2019 and prov["pilot_data_commit"]==PILOT_COMMIT)),
            "PROVENANCE_MISMATCH")
    return saved

def verify_catalog(token,account,opener=None):
    require(isinstance(token,str) and token and token.isascii() and not any(c.isspace() for c in token)
            and isinstance(account,str) and re.fullmatch(r"[A-Za-z0-9-]{1,128}",account),"MISSING_OR_INVALID_AUTH")
    req=Request(ENDPOINT+"/"+account+"/instruments?"+urlencode({"instruments":",".join(INSTRUMENTS)}),method="GET",
                headers={"Authorization":"Bearer "+token,"Accept":"application/json"})
    client=opener or build_opener(ProxyHandler({}),NoRedirect())
    try:
        with client.open(req,timeout=30) as response:
            require(response.status==200,"CATALOG_HTTP_STATUS")
            raw=response.read(MAX_RESPONSE_BYTES+1)
        require(0<len(raw)<=MAX_RESPONSE_BYTES,"CATALOG_RESPONSE_SIZE")
        obj=load_json(raw)
        require(isinstance(obj,dict) and isinstance(obj.get("instruments"),list),"CATALOG_INVALID")
        names=[i["name"] for i in obj["instruments"] if isinstance(i,dict) and isinstance(i.get("name"),str)]
        require(len(names)==len(obj["instruments"]) and len(names)==len(set(names))
                and set(INSTRUMENTS)<=set(names),"BASELINE_INSTRUMENT_UNAVAILABLE")
    except HTTPError as e:
        # Never follow an authentication-bearing redirect. Classify without exposing URL/account.
        suffix=""
        if e.code in (301,302,303,307,308):
            location=e.headers.get("Location","") if e.headers else ""
            try:
                origin=urlsplit(req.full_url)
                target=urlsplit(urljoin(req.full_url,location))
                if not location:
                    suffix="_NO_LOCATION"
                elif target.scheme != "https" or target.netloc != origin.netloc:
                    suffix="_OTHER_ORIGIN"
                elif target.path.rstrip("/") == origin.path.rstrip("/") and target.query==origin.query:
                    suffix="_SAME_RESOURCE"
                else:
                    suffix="_OTHER_RESOURCE"
            except ValueError:
                suffix="_INVALID_LOCATION"
        e.close()
        raise IngestError("CATALOG_HTTP_"+str(e.code)+suffix) from None
    except IngestError:
        raise
    except Exception:
        raise IngestError("CATALOG_UNVERIFIED") from None
    return True

def private_paths(pair,year):
    scope(pair,year)
    require(os.environ.get("GITHUB_ACTIONS")=="true" and os.environ.get("GITHUB_REPOSITORY")=="petabytedesigner/Algin"
            and os.environ.get("GITHUB_REF")==BRANCH and os.environ.get("GITHUB_EVENT_NAME")=="push"
            and os.environ.get("GITHUB_RUN_ATTEMPT")=="1" and os.environ.get("DATA_REPO_PRIVATE_VERIFIED")=="true"
            and os.environ.get("BULK_REQUEST_AUTHORIZED")=="true","BULK_RUN_NOT_AUTHORIZED")
    require(bool(os.environ.get("RUNNER_TEMP")),"RUNNER_TEMP_MISSING")
    tmp=Path(os.environ["RUNNER_TEMP"]).resolve()
    base=tmp/"algin-data-bulk"
    root=base/"snapshots"/"v1"/pair/str(year)
    staging=tmp/"algin-oanda-bulk-staging"
    require(base.is_dir() and not any(p.is_symlink() for p in (root,*root.parents,staging)),"PRIVATE_PATH_INVALID")
    return base,root,staging

def run(pair,year):
    base,root,staging=private_paths(pair,year)
    if root.exists():
        saved=validate_shard(root,pair,year)
        return saved,"REUSED_VERIFIED"
    require(not staging.exists(),"STAGING_ALREADY_EXISTS")
    staging.mkdir(mode=0o700)
    # Only a verified copy of the pinned OANDA pilot is reused, otherwise direct GET.
    pilot=base/"snapshots"/"pilot"/"EUR_USD"/"2019"
    use_pilot=pair=="EUR_USD" and year==2019 and pilot.is_dir()
    root.mkdir(parents=True,mode=0o700)
    if use_pilot:
        for gran in GRANS:
            for suffix in (".parquet",".receipt.json"):
                file_guard(pilot/(gran+suffix))
            restore(pilot,gran)
            for suffix in (".parquet",".receipt.json"):
                shutil.copyfile(pilot/(gran+suffix),root/(gran+suffix))
    else:
        token=os.environ.get("OANDA_API_TOKEN","")
        account=os.environ.get("OANDA_ACCOUNT_ID","")
        verify_catalog(token,account)
        lo,hi=bounds(year)
        for gran in GRANS:
            a,b=parse_time(lo,gran),parse_time(hi,gran)
            r=acquire(pair,a,b,staging,lambda i,x,y:request_page(i,x,y,token=token,account=account,granularity=gran),granularity=gran)
            p=staging/gran/pair/(a.strftime("%Y%m%dT%H%MZ")+"_"+b.strftime("%Y%m%dT%H%MZ"))/(pair+".parquet")
            require(hash_path(p)==r["parquet"]["sha256"],"STAGED_HASH_MISMATCH")
            shutil.copyfile(p,root/(gran+".parquet"))
            (root/(gran+".receipt.json")).write_bytes(canonical_json(r))
    manifest=inspect(root,pair,year)
    manifest["provenance"]={"kind":"VERIFIED_PILOT_REUSE" if use_pilot else "DIRECT_GET",
                            "code_sha":os.environ.get("GITHUB_SHA",""),
                            "workflow_run_id":os.environ.get("GITHUB_RUN_ID",""),
                            "pilot_data_commit":PILOT_COMMIT if use_pilot else None}
    (root/"manifest.json").write_bytes(canonical_json(manifest))
    return validate_shard(root,pair,year),"NEW_SHARD"

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--instrument",required=True,choices=INSTRUMENTS)
    p.add_argument("--year",required=True,type=int)
    p.add_argument("--verify-only",action="store_true")
    a=p.parse_args()
    try:
        if a.verify_only:
            _,root,_=private_paths(a.instrument,a.year)
            saved=validate_shard(root,a.instrument,a.year)
            mode="VERIFIED_BEFORE_PUBLICATION"
        else:
            saved,mode=run(a.instrument,a.year)
        # Counts and hashes only, not candles, prices, or broker/account metadata.
        print("BULK_SHARD_JSON "+json.dumps({"mode":mode,**saved},sort_keys=True,separators=(",",":")))
        return 0
    except IngestError as e:
        print("BLOCKED:",str(e))
        return 3
    except Exception:
        print("BLOCKED: UNEXPECTED_INTERNAL_ERROR")
        return 3

if __name__=="__main__":
    sys.exit(main())
