"""Re-read the authorized private EUR_USD 2019 snapshot, diagnose sparse bars.

Offline only. Report aggregate counts/hashes, never quote values or timestamps
of individual missing groups. No write to Data, no synthetic candles.
"""
from collections import Counter, defaultdict
from datetime import timedelta
from pathlib import Path
import argparse
import json
import os
import re
import sys
from .aggregate import checked_rows, read_verified, aggregate_m5, compare_direct, FIELDS
from .oanda_mba import SIDES, NY, IngestError, parse_time, nominal_week_open, coverage, windows

PAIR = "EUR_USD"
FROM = "2019-01-01T00:00:00Z"
TO = "2020-01-01T00:00:00Z"
PIN = {
    "M15": {"sha256":"8b36668acbdb61dda7026c47883a071ec40c8c09f602febb1fe5169569997764",
            "logical_sha256":"967147810e0c96e871a9c83d1f9477f8c54417ad0fa0a3cbf94457f3dda36142",
            "rows":24838,"bytes":1003559},
    "M5": {"sha256":"702d0b77772ed515c91d858c7d6a4f1c7ad9d203ced2508eb16a50a604192da2",
           "logical_sha256":"7c48f919fa8bb54e44113c41e0ed167c411527877eb70325d22cc4c51fac58a2",
           "rows":73983,"bytes":2509795},
}
STEP5 = timedelta(minutes=5)
STEP15 = timedelta(minutes=15)

def require(ok, code):
    if not ok:
        raise IngestError(code)

def unique_pairs(pairs):
    out = {}
    for k, v in pairs:
        require(k not in out, "DUPLICATE_JSON_KEY")
        out[k] = v
    return out

def read_json(path):
    require(path.is_file() and not path.is_symlink(), "INVALID_RECEIPT_PATH")
    with path.open(encoding="utf-8") as f:
        return json.load(f, object_pairs_hook=unique_pairs)

def check_pages(rows, receipt, gran, start, end):
    """Reconcile archived page metadata to actual stored per-window rows.
    Raw response bodies were not retained; their original SHA cannot be recomputed.
    """
    require(type(receipt["max_window_slots"]) is int and receipt["max_window_slots"] == 4000,
            "PAGE_LIMIT_MISMATCH")
    spans = list(windows(start, end, 4000, gran))
    pages = receipt["pages"]
    require(len(pages) == len(spans), "PAGE_COUNT_MISMATCH")
    require(receipt["pages_fetched"] + receipt["pages_reused"] == len(pages),
            "PAGE_FETCH_COUNT_MISMATCH")
    i = 0
    total = 0
    for page, (lo, hi) in zip(pages, spans):
        require(page["source"] == "OANDA_PRACTICE_V20_GET" and page["instrument"] == PAIR
                and page["granularity"] == gran and page["price"] == "MBA"
                and page["smooth"] is False and page["include_first"] is True
                and page["units"] == 1 and page["schema_version"] == 1,
                "PAGE_METADATA_MISMATCH")
        require(parse_time(page["from"], gran) == lo and
                parse_time(page["to_exclusive"], gran) == hi, "PAGE_WINDOW_MISMATCH")
        require(isinstance(page["sha256"], str) and re.fullmatch(r"[0-9a-f]{64}", page["sha256"])
                and type(page["bytes"]) is int and page["bytes"] > 0
                and type(page["rows"]) is int and page["rows"] >= 0,
                "INVALID_PAGE_RECEIPT")
        old = i
        while i < len(rows) and rows[i]["time"] < hi:
            require(rows[i]["time"] >= lo, "ROW_OUTSIDE_PAGE")
            i += 1
        require(i - old == page["rows"], "PAGE_ROW_COUNT_MISMATCH")
        total += page["rows"]
    require(total == len(rows) == i, "PAGE_ROW_TOTAL_MISMATCH")
    return {"pages":len(pages), "rows":total, "raw_response_hash_recomputed":False}

def restore(shard, gran):
    receipt = read_json(shard/(gran+".receipt.json"))
    require(receipt["status"] == "ACQUIRED_UNCERTIFIED" and
            receipt["source"] == "OANDA_PRACTICE_V20_GET" and
            receipt["instrument"] == PAIR and receipt["price"] == "MBA" and
            receipt["granularity"] == gran and receipt["from"] == FROM and
            receipt["to_exclusive"] == TO and receipt["data_certified"] is False and
            receipt["backtest_permitted"] is False and receipt["broker_writes"] is False and
            receipt["news_used"] is False, "RECEIPT_SCOPE_MISMATCH")
    require(all(receipt["parquet"][k] == v for k,v in PIN[gran].items()), "SNAPSHOT_PIN_MISMATCH")
    path = shard/(gran+".parquet")
    require(path.is_file() and not path.is_symlink() and path.stat().st_size == PIN[gran]["bytes"],
            "PARQUET_SIZE_MISMATCH")
    table = read_verified(path, receipt)
    rows = checked_rows(table, gran, PAIR, 5 if gran=="M5" else 15)
    start, end = parse_time(FROM, gran), parse_time(TO, gran)
    require(rows and rows[0]["time"] >= start and rows[-1]["time"] < end, "ROW_OUTSIDE_YEAR")
    require(coverage(rows, start, end, gran) == receipt["coverage"], "COVERAGE_RECEIPT_MISMATCH")
    recon = check_pages(rows, receipt, gran, start, end)
    return table, rows, {"pin":PIN[gran], "pages":recon, "coverage_verified":True}

def observed_fields(items):
    # Compare only actual rows for diagnosis; do not emit a derived OHLC candle.
    out = {"volume":sum(r["volume"] for r in items)}
    for side in SIDES:
        out[side+"_open"] = items[0][side+"_open"]
        out[side+"_high"] = max(r[side+"_high"] for r in items)
        out[side+"_low"] = min(r[side+"_low"] for r in items)
        out[side+"_close"] = items[-1][side+"_close"]
    return out

def categorize_groups(m5, m15):
    bins = defaultdict(list)
    for row in m5:
        t = row["time"]
        bins[t.replace(minute = (t.minute//15)*15)].append(row)
    direct = {row["time"]:row for row in m15}
    require(len(direct) == len(m15), "DUPLICATE_M15")
    counts = Counter()
    positions = Counter()
    group_sizes = Counter()
    hours = Counter()
    volume_status = Counter()
    mismatches = Counter()
    for t in sorted(set(bins)|set(direct)):
        items = bins[t]
        expected = [t + i*STEP5 for i in range(3)]
        actual = [r["time"] for r in items]
        require(actual == sorted(set(actual)) and set(actual) <= set(expected), "INVALID_GROUP_GRID")
        if t not in direct:
            counts["m5_group_without_direct_m15"] += 1
            continue
        n = len(items)
        group_sizes[str(n)] += 1
        if not n:
            counts["direct_without_any_m5"] += 1
            continue
        vals = observed_fields(items)
        bad = [k for k in FIELDS if vals[k] != direct[t][k]]
        if n == 3:
            counts["full_group"] += 1
            counts["full_exact"] += not bad
            counts["full_mismatch"] += bool(bad)
            continue
        counts["partial_group"] += 1
        counts["partial_source_rows"] += n
        counts["missing_m5_inside_partial"] += 3-n
        for i, stamp in enumerate(expected):
            if stamp not in actual:
                positions[str(i)] += 1
                if nominal_week_open(stamp):
                    counts["partial_missing_nominal_open"] += 1
                else:
                    counts["partial_missing_nominal_closed"] += 1
        hours[f"{t.astimezone(NY).hour:02d}"] += 1
        delta = direct[t]["volume"] - vals["volume"]
        volume_status["equal" if delta==0 else "direct_gt_observed" if delta>0 else "direct_lt_observed"] += 1
        counts["partial_observed_exact"] += not bad
        counts["partial_observed_mismatch"] += bool(bad)
        mismatches.update(bad)
    keys = ("m5_group_without_direct_m15","direct_without_any_m5","full_group","full_exact",
        "full_mismatch","partial_group","partial_source_rows","missing_m5_inside_partial",
        "partial_missing_nominal_open","partial_missing_nominal_closed","partial_observed_exact",
        "partial_observed_mismatch")
    require(sum(group_sizes.values()) == len(m15), "GROUP_COUNT_MISMATCH")
    require(sum(positions.values()) == counts["missing_m5_inside_partial"], "MISSING_COUNT_MISMATCH")
    return {"counts":{k:counts[k] for k in keys},"direct_groups_by_m5_count":{str(i):group_sizes[str(i)] for i in range(4)},
            "missing_positions":{"first":positions["0"],"middle":positions["1"],"last":positions["2"]},
            "partial_group_ny_hours":{f"{i:02d}":hours[f"{i:02d}"] for i in range(24)},
            "partial_volume_comparison":{k:volume_status[k] for k in ("equal","direct_gt_observed","direct_lt_observed")},
            "partial_mismatch_by_field":{k:mismatches[k] for k in FIELDS}}

def open_missing_runs(rows, gran, start, end):
    step = STEP5 if gran == "M5" else STEP15
    present = {r["time"] for r in rows}
    first,last = min(present),max(present)
    lengths, hours, weekdays = Counter(),Counter(),Counter()
    inner = outer = run = longest = 0
    def close_run(n):
        if n:
            lengths["1" if n==1 else "2-4" if n<=4 else "5-12" if n<=12 else "13+"] += 1
    t = start
    while t < end:
        if nominal_week_open(t) and t not in present:
            run += 1
            longest = max(longest, run)
            if first <= t <= last:
                inner += 1
                ny=t.astimezone(NY)
                hours[f"{ny.hour:02d}"] += 1
                weekdays[str(ny.weekday())] += 1
            else:
                outer += 1
        else:
            close_run(run)
            run=0
        t += step
    close_run(run)
    return {"internal_missing_nominal_open":inner,"outside_observed_missing_nominal_open":outer,
            "longest_nominal_open_missing_run_slots":longest,
            "run_length_histogram":{k:lengths[k] for k in ("1","2-4","5-12","13+")},
            "internal_missing_ny_hours":{f"{i:02d}":hours[f"{i:02d}"] for i in range(24)},
            "internal_missing_ny_weekdays":{str(i):weekdays[str(i)] for i in range(7)},
            "holiday_and_tradeability_verified":False}

def run(shard, commit):
    require(re.fullmatch(r"[0-9a-f]{40}",commit), "INVALID_DATA_COMMIT")
    require(os.environ.get("GITHUB_ACTIONS")=="true" and
            os.environ.get("GITHUB_REPOSITORY")=="petabytedesigner/Algin" and
            os.environ.get("GITHUB_REF")=="refs/heads/research/algin-backtest-v1-2026-12-13",
            "RUNNER_NOT_AUTHORIZED")
    runner=Path(os.environ["RUNNER_TEMP"]).resolve()
    expected=runner/"algin-data-verify"/"snapshots"/"pilot"/PAIR/"2019"
    require(shard.resolve()==expected and not any(p.is_symlink() for p in (shard,*shard.parents)),
            "INVALID_PRIVATE_SNAPSHOT_PATH")
    t15,r15,v15=restore(shard,"M15")
    t5,r5,v5=restore(shard,"M5")
    saved=read_json(shard/"comparison.json")
    derived, agg=aggregate_m5(t5,PAIR,"M15")
    compare=compare_direct(derived,t15,PAIR,"M15")
    require(saved["aggregation"]==agg and saved["comparison"]==compare
            and saved["data_certified"] is False and saved["backtest_permitted"] is False,
            "SAVED_COMPARISON_MISMATCH")
    g=categorize_groups(r5,r15)
    counts=g["counts"]
    require(counts["full_group"]==agg["full_groups"] and
            counts["partial_group"]==agg["partial_groups"] and
            counts["partial_source_rows"]==agg["partial_source_rows"] and
            counts["full_mismatch"]==compare["mismatched_rows"], "INDEPENDENT_GROUP_MISMATCH")
    return {
       "status":"RESTORE_VERIFIED_COVERAGE_UNCERTIFIED","data_commit":commit,
       "data_certified":False,"backtest_permitted":False,"synthetic_candles":0,
       "oanda_calls":0,"broker_writes":False,"private_data_writes":False,
       "verified":{"M15":v15,"M5":v5},"prior_comparison_reproduced":True,
       "group_diagnostics":g,
       "missing_nominal_open":{
           "M15":open_missing_runs(r15,"M15",parse_time(FROM,"M15"),parse_time(TO,"M15")),
           "M5":open_missing_runs(r5,"M5",parse_time(FROM,"M5"),parse_time(TO,"M5"))},
       "partial_exact_is_evidence_compatible_with_no_quote_updates_not_proof":True}

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--snapshot",type=Path,required=True)
    p.add_argument("--data-commit",required=True)
    a=p.parse_args()
    try:
        result=run(a.snapshot,a.data_commit)
        print("DIAGNOSTIC_JSON "+json.dumps(result,sort_keys=True,separators=(",",":")))
    except IngestError as e:
        print("BLOCKED:",str(e))
        return 3
    except Exception:
        print("BLOCKED: UNEXPECTED_DIAGNOSTIC_ERROR")
        return 3
    return 0

if __name__=="__main__":
    sys.exit(main())
