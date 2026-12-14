"""Exact Decimal OHLC aggregation of complete UTC M5 groups; no inferred bars."""
from collections import Counter
from datetime import timedelta
from pathlib import Path
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
from .oanda_mba import SCHEMA, SIDES, IngestError, canonical_rows_hash, hash_path

TARGETS = {"M15": 15, "M30": 30, "H1": 60}
PRICES = tuple(f"{side}_{field}" for side in SIDES for field in ("open", "high", "low", "close"))
FIELDS = ("volume", *PRICES)

def read_verified(path, receipt):
    path = Path(path)
    table = pq.read_table(path)
    if not table.schema.equals(SCHEMA):
        raise IngestError("PARQUET_SCHEMA_MISMATCH")
    rows = table.to_pylist()
    p = receipt["parquet"]
    if (table.num_rows != p["rows"] or hash_path(path) != p["sha256"]
            or canonical_rows_hash(rows) != p["logical_sha256"]):
        raise IngestError("PARQUET_HASH_MISMATCH")
    return table

def checked_rows(table, granularity, instrument, minutes):
    if not table.schema.equals(SCHEMA):
        raise IngestError("PARQUET_SCHEMA_MISMATCH")
    rows = table.to_pylist()
    prior = None
    for row in rows:
        t = row["time"]
        if (t is None or t.utcoffset() != timedelta(0) or t.second or t.microsecond
                or t.minute % minutes or (prior is not None and t <= prior)
                or row["instrument"] != instrument or row["granularity"] != granularity
                or row["complete"] is not True or type(row["volume"]) is not int
                or row["volume"] < 0):
            raise IngestError("AGG_SOURCE_ROW_INVALID")
        prior = t
        for side in SIDES:
            o,h,l,c = (row[f"{side}_{k}"] for k in ("open","high","low","close"))
            if any(v is None or not v.is_finite() or v <= 0 for v in (o,h,l,c)):
                raise IngestError("AGG_SOURCE_PRICE_INVALID")
            if not (l <= o <= h and l <= c <= h):
                raise IngestError("AGG_SOURCE_OHLC_INVALID")
        if any(row[f"bid_{k}"] >= row[f"ask_{k}"] for k in ("open","close")):
            raise IngestError("AGG_SOURCE_SPREAD_INVALID")
    return rows

def aggregate_m5(table, instrument, target):
    if target not in TARGETS:
        # H2/H4 need broker day/session alignment separately validated.
        raise IngestError("AGG_TARGET_ALIGNMENT_UNVERIFIED")
    minutes = TARGETS[target]
    required = minutes // 5
    rows = checked_rows(table, "M5", instrument, 5)
    if not rows:
        return pa.Table.from_pylist([], schema=SCHEMA), {"source_rows":0,"full_groups":0,"partial_groups":0,"partial_source_rows":0}
    df = pd.DataFrame.from_records(rows)
    # UTC, left-labeled bins. Never rely on pandas numeric float coercion for prices.
    df["time"] = pd.to_datetime(df["time"], utc=True)
    grouped = df.groupby(df["time"].dt.floor(f"{minutes}min"), sort=True)
    result = []
    partial = partial_rows = 0
    for t, group in grouped:
        items = group.to_dict("records")
        expected = [t + timedelta(minutes=5*j) for j in range(required)]
        if [r["time"] for r in items] != expected:
            partial += 1
            partial_rows += len(items)
            continue
        volume = sum(int(r["volume"]) for r in items)
        if volume > 2**63-1:
            raise IngestError("AGG_VOLUME_OVERFLOW")
        row = {"time":t.to_pydatetime(),"instrument":instrument,"granularity":target,
               "complete":True,"volume":volume}
        for side in SIDES:
            row[f"{side}_open"] = items[0][f"{side}_open"]
            row[f"{side}_high"] = max(r[f"{side}_high"] for r in items)
            row[f"{side}_low"] = min(r[f"{side}_low"] for r in items)
            row[f"{side}_close"] = items[-1][f"{side}_close"]
        result.append(row)
    if len(rows) != len(result)*required + partial_rows:
        raise IngestError("AGG_COUNT_MISMATCH")
    return pa.Table.from_pylist(result,schema=SCHEMA), {
        "source_rows":len(rows),"full_groups":len(result),
        "partial_groups":partial,"partial_source_rows":partial_rows}

def compare_direct(derived, original, instrument, target):
    if target not in TARGETS:
        raise IngestError("AGG_TARGET_ALIGNMENT_UNVERIFIED")
    d=checked_rows(derived,target,instrument,TARGETS[target])
    o=checked_rows(original,target,instrument,TARGETS[target])
    a={r["time"]:r for r in d}
    b={r["time"]:r for r in o}
    overlap=a.keys() & b.keys()
    differences=Counter()
    mismatched=0
    for t in overlap:
        fields=[k for k in FIELDS if a[t][k] != b[t][k]]
        differences.update(fields)
        mismatched += bool(fields)
    equal=(bool(overlap) and not mismatched and a.keys()==b.keys())
    return {"status":"EXACT_MATCH" if equal else "PARITY_NOT_PROVEN",
            "target":target,"derived_rows":len(d),"direct_rows":len(o),
            "overlap_rows":len(overlap),"mismatched_rows":mismatched,
            "direct_only_rows":len(b.keys()-a.keys()),"derived_only_rows":len(a.keys()-b.keys()),
            "mismatch_by_field":{k:differences[k] for k in FIELDS},
            "derived_logical_sha256":canonical_rows_hash(d),
            "direct_logical_sha256":canonical_rows_hash(o),
            "data_certified":False,"backtest_permitted":False}
