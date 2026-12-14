"""Private Data: GET-only OANDA Practice M5/M15 MBA acquisition, adapted from ALGIN pilot. No orders."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import tempfile
import time
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener
from zoneinfo import ZoneInfo

import pyarrow as pa
import pyarrow.parquet as pq

UTC = timezone.utc
NY = ZoneInfo("America/New_York")
BAR = timedelta(minutes=15)  # default M15 compatibility
BARS = {"M5": timedelta(minutes=5), "M15": BAR}


def bar_for(granularity):
    if granularity not in BARS:
        raise IngestError("UNSUPPORTED_GRANULARITY")
    return BARS[granularity]
MAX_SLOTS = 4000
MAX_DAYS = 366
MAX_RESPONSE_BYTES = 20 * 1024 * 1024
MAX_ATTEMPTS = 3
ENDPOINT = "https://api-fxpractice.oanda.com/v3/accounts"
INSTRUMENTS = ("EUR_USD", "GBP_USD", "USD_JPY", "AUD_USD", "USD_CAD",
               "NZD_USD", "EUR_JPY", "GBP_JPY")
SIDES = ("mid", "bid", "ask")
FIELDS = ("o", "h", "l", "c")
OHLC = {"o": "open", "h": "high", "l": "low", "c": "close"}
PRICE = pa.decimal128(20, 10)
SCHEMA = pa.schema([
    ("time", pa.timestamp("us", tz="UTC")),
    ("instrument", pa.string()),
    ("granularity", pa.string()),
    ("complete", pa.bool_()),
    ("volume", pa.int64()),
] + [(f"{side}_{OHLC[field]}", PRICE) for side in SIDES for field in FIELDS])


class IngestError(Exception):
    """Fixed, non-sensitive error code. Never emit a broker response or URL."""


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def iso(t):
    return t.astimezone(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def parse_time(value, granularity="M15"):
    minutes = bar_for(granularity).seconds // 60
    if not isinstance(value, str) or not re.fullmatch(
        r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.0{1,9})?Z", value
    ):
        raise IngestError("INVALID_UTC_TIME")
    try:
        stamp = datetime.fromisoformat(value[:-1] + "+00:00")
    except ValueError:
        raise IngestError("INVALID_UTC_TIME") from None
    if stamp.second or stamp.microsecond or stamp.minute % minutes:
        raise IngestError("OFF_GRID_" + granularity)
    return stamp


def digest(data):
    return hashlib.sha256(data).hexdigest()


def hash_path(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def canonical_json(obj):
    return (json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
            + "\n").encode("ascii")


def _no_duplicates(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise IngestError("DUPLICATE_JSON_KEY")
        result[key] = value
    return result


def _invalid_constant(_):
    raise IngestError("NONFINITE_JSON")


def load_json(raw):
    try:
        return json.loads(raw, object_pairs_hook=_no_duplicates,
                          parse_constant=_invalid_constant)
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError):
        raise IngestError("MALFORMED_JSON") from None


def windows(start, end, max_slots=MAX_SLOTS, granularity="M15"):
    bar = bar_for(granularity)
    if (type(max_slots) is not int or not 1 <= max_slots <= MAX_SLOTS
            or not isinstance(start, datetime) or not isinstance(end, datetime)
            or start.utcoffset() != timedelta(0) or end.utcoffset() != timedelta(0)
            or parse_time(iso(start), granularity) != start or parse_time(iso(end), granularity) != end
            or not start < end or end-start > timedelta(days=MAX_DAYS)):
        raise IngestError("INVALID_WINDOW")
    cur = start
    while cur < end:
        stop = min(end, cur + bar * max_slots)
        yield cur, stop
        cur = stop


def price(value):
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{1,8}(?:\.[0-9]{1,10})?", value):
        raise IngestError("INVALID_PRICE_DECIMAL")
    try:
        result = Decimal(value).quantize(Decimal("0.0000000001"))
    except InvalidOperation:
        raise IngestError("INVALID_PRICE_DECIMAL") from None
    if not result.is_finite() or not 0 < result < Decimal("1000000"):
        raise IngestError("INVALID_PRICE_RANGE")
    return result


def parse_page(raw, instrument, start, end, granularity="M15"):
    bar = bar_for(granularity)
    if not isinstance(raw, bytes) or not raw or len(raw) > MAX_RESPONSE_BYTES:
        raise IngestError("INVALID_RESPONSE_SIZE")
    obj = load_json(raw)
    if (not isinstance(obj, dict) or obj.get("instrument") != instrument
            or obj.get("granularity") != granularity or not isinstance(obj.get("candles"), list)
            or len(obj["candles"]) > int((end-start)/bar)):
        raise IngestError("UNEXPECTED_RESPONSE")
    rows = []
    prior = None
    for candle in obj["candles"]:
        if not isinstance(candle, dict) or candle.get("complete") is not True:
            raise IngestError("INCOMPLETE_CANDLE")
        stamp = parse_time(candle.get("time"), granularity)
        if stamp < start or stamp >= end:
            raise IngestError("OUT_OF_WINDOW_CANDLE")
        if prior is not None and stamp <= prior:
            raise IngestError("DUPLICATE_OR_REVERSED_CANDLE")
        prior = stamp
        volume = candle.get("volume")
        if type(volume) is not int or not 0 <= volume <= 2**63-1:
            raise IngestError("INVALID_VOLUME")
        row = {"time": stamp, "instrument": instrument, "granularity": granularity,
               "complete": True, "volume": volume}
        for side in SIDES:
            obj_side = candle.get(side)
            if not isinstance(obj_side, dict) or set(obj_side) != set(FIELDS):
                raise IngestError("MISSING_MBA_SIDE")
            p = {k: price(obj_side[k]) for k in FIELDS}
            if not (p["l"] <= p["o"] <= p["h"] and p["l"] <= p["c"] <= p["h"]):
                raise IngestError("INVALID_OHLC")
            row.update({f"{side}_{OHLC[k]}": p[k] for k in FIELDS})
        for k in ("open", "close"):
            if row[f"bid_{k}"] >= row[f"ask_{k}"]:
                raise IngestError("LOCKED_OR_CROSSED_BID_ASK")
        rows.append(row)
    return rows


def request_page(instrument, start, end, *, token, account,
                 opener=None, sleep=time.sleep, granularity="M15"):
    if (instrument not in INSTRUMENTS or not isinstance(token, str)
            or not token or not token.isascii() or any(c.isspace() for c in token)
            or not isinstance(account, str)
            or not re.fullmatch(r"[A-Za-z0-9-]{1,128}", account)):
        raise IngestError("MISSING_OR_INVALID_AUTH")
    if len(list(windows(start, end, granularity=granularity))) != 1 or end > datetime.now(UTC):
        raise IngestError("INVALID_GET_WINDOW")
    # Explicit GET, fixed HTTPS host/path and no redirected requests or proxy.
    url = ENDPOINT + "/" + account + "/instruments/" + instrument + "/candles"
    query = urlencode({"from": iso(start), "to": iso(end), "granularity": granularity,
                       "price": "MBA", "smooth": "false", "includeFirst": "true",
                       "units": "1"})
    req = Request(url + "?" + query, method="GET", headers={
        "Authorization": "Bearer " + token, "Accept": "application/json",
        "Accept-Datetime-Format": "RFC3339"})
    client = opener or build_opener(ProxyHandler({}), NoRedirect())
    for attempt in range(MAX_ATTEMPTS):
        try:
            with client.open(req, timeout=30) as response:
                if response.status != 200:
                    raise IngestError("UNEXPECTED_HTTP_STATUS")
                raw = response.read(MAX_RESPONSE_BYTES+1)
                if len(raw) > MAX_RESPONSE_BYTES:
                    raise IngestError("RESPONSE_TOO_LARGE")
                return raw, attempt+1
        except HTTPError as exc:
            code = exc.code
            retry_after = exc.headers.get("Retry-After", "") if exc.headers else ""
            exc.close()
            if code not in (429, 500, 502, 503, 504):
                # Whitelist numeric status only; never echo URL/body/headers.
                raise IngestError("HTTP_" + str(code)) from None
            wait = 2**attempt
            if retry_after:
                if retry_after.isdigit():
                    wait = max(wait, int(retry_after))
                else:
                    try:
                        retry_time = parsedate_to_datetime(retry_after)
                        if retry_time.tzinfo is None:
                            raise ValueError()
                        wait = max(wait, (retry_time-datetime.now(UTC)).total_seconds())
                    except (ValueError, TypeError, OverflowError):
                        raise IngestError("UNVERIFIED_RETRY_AFTER") from None
            if wait > 30 or attempt+1 == MAX_ATTEMPTS:
                raise IngestError("HTTP_RETRY_LIMIT_" + str(code)) from None
            sleep(wait)
        except (URLError, TimeoutError, OSError):
            if attempt+1 == MAX_ATTEMPTS:
                raise IngestError("GET_NETWORK_RETRY_LIMIT") from None
            sleep(2**attempt)
    raise IngestError("GET_RETRY_LIMIT")


def _atomic_new(path, raw):
    if path.exists() or path.is_symlink():
        raise IngestError("IMMUTABLE_OUTPUT_EXISTS")
    with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".staging-", delete=False) as f:
        tmp = Path(f.name)
        try:
            f.write(raw)
            f.flush()
            os.fsync(f.fileno())
        except BaseException:
            tmp.unlink(missing_ok=True)
            raise
    try:
        # Atomic publication of a new file, without overwriting an existing one.
        os.link(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def _page(root, instrument, start, end, fetch, granularity):
    stem = start.strftime("%Y%m%dT%H%MZ") + "_" + end.strftime("%Y%m%dT%H%MZ")
    raw_path = root / (stem + ".json")
    meta_path = root / (stem + ".receipt.json")
    ctx = {"schema_version": 1, "source": "OANDA_PRACTICE_V20_GET",
           "instrument": instrument, "granularity": granularity, "price": "MBA",
           "smooth": False, "include_first": True, "units": 1,
           "from": iso(start), "to_exclusive": iso(end)}
    if raw_path.is_symlink() or meta_path.is_symlink():
        raise IngestError("UNTRUSTED_STAGING_PATH")
    if raw_path.exists() != meta_path.exists():
        raise IngestError("ORPHANED_STAGING_PAGE")
    if raw_path.exists():
        if not raw_path.is_file() or not meta_path.is_file() or raw_path.stat().st_size > MAX_RESPONSE_BYTES:
            raise IngestError("UNTRUSTED_STAGING_PAGE")
        raw = raw_path.read_bytes()
        meta = load_json(meta_path.read_bytes())
        rows = parse_page(raw, instrument, start, end, granularity)
        if (not isinstance(meta, dict) or set(meta) != set(ctx) | {"sha256", "bytes", "rows", "attempts"}
                or any(meta.get(k) != v for k, v in ctx.items())
                or meta.get("sha256") != digest(raw) or meta.get("bytes") != len(raw)
                or meta.get("rows") != len(rows) or type(meta.get("attempts")) is not int
                or not 1 <= meta["attempts"] <= MAX_ATTEMPTS):
            raise IngestError("STAGING_RECEIPT_MISMATCH")
        return rows, meta, True
    raw, attempts = fetch(instrument, start, end)
    rows = parse_page(raw, instrument, start, end, granularity)
    if type(attempts) is not int or not 1 <= attempts <= MAX_ATTEMPTS:
        raise IngestError("INVALID_ATTEMPT_COUNT")
    meta = {**ctx, "sha256": digest(raw), "bytes": len(raw), "rows": len(rows),
            "attempts": attempts}
    _atomic_new(raw_path, raw)
    _atomic_new(meta_path, canonical_json(meta))
    return rows, meta, False


def nominal_week_open(stamp):
    ny = stamp.astimezone(NY)
    return not (ny.weekday() == 5
                or (ny.weekday() == 6 and ny.hour < 17)
                or (ny.weekday() == 4 and ny.hour >= 17))


def coverage(rows, start, end, granularity="M15"):
    bar = bar_for(granularity)
    seen = {row["time"] for row in rows}
    if len(seen) != len(rows):
        raise IngestError("DUPLICATE_ACROSS_PAGES")
    months = defaultdict(Counter)
    first = rows[0]["time"] if rows else None
    last = rows[-1]["time"] if rows else None
    t = start
    while t < end:
        c = months[t.strftime("%Y-%m")]
        c["requested_slots"] += 1
        if t in seen:
            c["received"] += 1
            if not nominal_week_open(t):
                c["received_outside_nominal_week"] += 1
        else:
            c["missing"] += 1
            if not nominal_week_open(t):
                c["missing_nominal_week_closed"] += 1
            else:
                c["missing_nominal_week_open"] += 1
                # Outside observed coverage is still absent, no invented closure.
                if first is None or t < first or t > last:
                    c["missing_open_outside_observed_coverage"] += 1
        t += bar
    keys = ("requested_slots", "received", "missing", "received_outside_nominal_week",
            "missing_nominal_week_closed", "missing_nominal_week_open",
            "missing_open_outside_observed_coverage")
    by_month = {k: {x: v[x] for x in keys} for k,v in sorted(months.items())}
    years = defaultdict(Counter)
    for m, values in by_month.items():
        years[m[:4]].update(values)
    by_year = {k: {x: v[x] for x in keys} for k,v in sorted(years.items())}
    total = Counter()
    for values in by_month.values():
        total.update(values)
    return {"first": iso(first) if first else None, "last": iso(last) if last else None,
            "months": by_month, "years": by_year, "total": {k: total[k] for k in keys},
            "zero_volume_rows": sum(row["volume"] == 0 for row in rows),
            "holiday_verification": "NOT_PERFORMED",
            "week_open_missing_not_auto_repaired": True}


def canonical_rows_hash(rows):
    h = hashlib.sha256()
    for row in rows:
        enc = {k: (iso(v) if isinstance(v, datetime) else
                   format(v, "f") if isinstance(v, Decimal) else v)
               for k, v in row.items()}
        h.update(canonical_json(enc))
    return h.hexdigest()


def parquet_write(path, rows):
    table = pa.Table.from_pylist(rows, schema=SCHEMA)
    if path.is_symlink():
        raise IngestError("UNTRUSTED_PARQUET_PATH")
    if path.exists():
        if not path.is_file() or not pq.read_table(path).equals(table):
            raise IngestError("PARQUET_REUSE_MISMATCH")
    else:
        with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".staging-", delete=False) as f:
            tmp = Path(f.name)
        try:
            pq.write_table(table, tmp, compression="zstd", use_dictionary=False)
            with tmp.open("rb") as f:
                os.fsync(f.fileno())
            os.link(tmp, path)
        finally:
            tmp.unlink(missing_ok=True)
    if not pq.read_table(path).equals(table):
        raise IngestError("PARQUET_ROUNDTRIP_MISMATCH")
    return {"sha256": hash_path(path), "logical_sha256": canonical_rows_hash(rows),
            "bytes": path.stat().st_size, "columns": table.column_names,
            "rows": table.num_rows, "price_type": str(PRICE)}


def acquire(instrument, start, end, root, fetch, *, max_slots=MAX_SLOTS, now=None, granularity="M15"):
    if instrument not in INSTRUMENTS:
        raise IngestError("INSTRUMENT_NOT_APPROVED")
    clock = now or datetime.now(UTC)
    if end > clock:
        raise IngestError("FUTURE_WINDOW")
    spans = list(windows(start, end, max_slots, granularity))
    root = Path(root) / granularity / instrument / (start.strftime("%Y%m%dT%H%MZ")+"_"+end.strftime("%Y%m%dT%H%MZ"))
    if root.is_symlink():
        raise IngestError("UNTRUSTED_OUTPUT_PATH")
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    lock = root / ".acquire.lock"
    try:
        lock.mkdir(mode=0o700)
    except FileExistsError:
        raise IngestError("STAGING_LOCKED") from None
    rows, receipts = [], []
    reused = 0
    try:
        for a,b in spans:
            page, meta, resumed = _page(root, instrument, a,b,fetch,granularity)
            if rows and page and page[0]["time"] <= rows[-1]["time"]:
                raise IngestError("DUPLICATE_ACROSS_PAGES")
            rows.extend(page)
            receipts.append(meta)
            reused += int(resumed)
        counts = coverage(rows, start, end, granularity)
        p = parquet_write(root / (instrument+".parquet"), rows)
        return {"schema_version": 1, "source":"OANDA_PRACTICE_V20_GET",
                "instrument": instrument, "granularity":granularity, "price":"MBA",
                "from": iso(start), "to_exclusive": iso(end),
                "status": "NO_DATA" if not rows else "ACQUIRED_UNCERTIFIED",
                "pages": receipts, "pages_fetched": len(receipts)-reused,
                "pages_reused": reused, "max_window_slots":max_slots,
                "coverage":counts, "parquet":p,
                "broker_writes":False, "news_used":False,
                "broker_tradeability_verified":False,
                "data_certified":False, "backtest_permitted":False}
    finally:
        lock.rmdir()


def main():
    parser = argparse.ArgumentParser(description="Bounded GET-only research MBA ingestion")
    parser.add_argument("--instrument", required=True, choices=INSTRUMENTS)
    parser.add_argument("--granularity", choices=tuple(BARS), default="M15")
    parser.add_argument("--start", required=True)
    parser.add_argument("--end", required=True)
    parser.add_argument("--staging", required=True, type=Path)
    parser.add_argument("--receipt", required=True, type=Path)
    args = parser.parse_args()
    code = 0
    # Receipt is sanitized, not an authorization or a substitute for raw data.
    common = {"instrument":args.instrument, "granularity":args.granularity, "broker_writes":False, "news_used":False,
              "data_certified":False, "backtest_permitted":False,
              "code_sha":os.environ.get("GITHUB_SHA","UNSET"),
              "workflow_run_id":os.environ.get("GITHUB_RUN_ID","UNSET"),
              "workflow_run_attempt":os.environ.get("GITHUB_RUN_ATTEMPT","UNSET"),
              "python_version":sys.version.split()[0], "pyarrow_version":pa.__version__}
    try:
        start, end = parse_time(args.start,args.granularity), parse_time(args.end,args.granularity)
        token = os.environ.get("OANDA_API_TOKEN", "")
        account = os.environ.get("OANDA_ACCOUNT_ID", "")
        result = acquire(args.instrument, start, end, args.staging,
                         lambda i,a,b: request_page(i,a,b,token=token,account=account,granularity=args.granularity),
                         granularity=args.granularity)
        if result["status"] == "NO_DATA":
            code = 3
    except IngestError as e:
        result = {"status":"BLOCKED","reason_code":str(e)}
        code = 3
    except Exception:
        result = {"status":"BLOCKED","reason_code":"UNEXPECTED_INTERNAL_ERROR"}
        code = 3
    args.receipt.parent.mkdir(parents=True, exist_ok=True)
    _atomic_new(args.receipt, canonical_json({**result, **common}))
    print(json.dumps({"status": result["status"], "rows":result.get("parquet",{}).get("rows",0),
                      "reason_code":result.get("reason_code","NONE")}))
    return code


if __name__ == "__main__":
    sys.exit(main())
