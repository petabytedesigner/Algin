"""Strict, research-only gate for a bounded MT5 USD/EUR quarter export.

The MT5 API returns trade-server clocks. This module never infers UTC,
historic point-in-time schedules, or authorization for a P/L backtest.
"""
from __future__ import annotations

import argparse
import csv
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path


MARKER = b"ALGIN_MT5_QUARTER_COMPLETE_V1\n"
RAW_HEADER = [
    "schema_version", "year", "quarter", "month", "source_currency",
    "value_id", "event_id", "server_time", "importance_code",
    "time_mode_code", "event_code", "event_name",
]
WINDOWS_HEADER = [
    "year", "quarter", "month", "source_currency",
    "range_start_server", "range_end_server", "returned_count", "error_code",
]
STAMP = "%Y.%m.%d %H:%M:%S"


class QuarterEvidenceError(ValueError):
    """A quarter is incomplete, inconsistent, or malformed."""


def _clock(value):
    if not isinstance(value, str):
        raise QuarterEvidenceError("MT5_QUARTER_TIMESTAMP_INVALID")
    try:
        parsed = datetime.strptime(value, STAMP)
    except ValueError as exc:
        raise QuarterEvidenceError("MT5_QUARTER_TIMESTAMP_INVALID") from exc
    if parsed.strftime(STAMP) != value:
        raise QuarterEvidenceError("MT5_QUARTER_TIMESTAMP_INVALID")
    return parsed


def _integer(value, *, minimum=0):
    if not isinstance(value, str) or not value.isascii() or not value.isdecimal():
        raise QuarterEvidenceError("MT5_QUARTER_INTEGER_INVALID")
    number = int(value)
    if number < minimum:
        raise QuarterEvidenceError("MT5_QUARTER_INTEGER_INVALID")
    return number


def _rows(raw: bytes, header: list[str], *, max_size: int, max_rows: int):
    if not isinstance(raw, bytes) or not 0 < len(raw) <= max_size:
        raise QuarterEvidenceError("MT5_QUARTER_FILE_SIZE_INVALID")
    try:
        reader = csv.DictReader(raw.decode("utf-8-sig").splitlines(), strict=True)
        if reader.fieldnames != header:
            raise QuarterEvidenceError("MT5_QUARTER_SCHEMA_INVALID")
        result = []
        for index, row in enumerate(reader):
            if (index >= max_rows or None in row
                or any(v is None for v in row.values())):
                raise QuarterEvidenceError("MT5_QUARTER_ROW_MALFORMED")
            result.append(row)
        return result
    except (UnicodeError, csv.Error) as exc:
        raise QuarterEvidenceError("MT5_QUARTER_CSV_INVALID") from exc


def _months(year: int, quarter: int):
    if type(year) is not int or type(quarter) is not int:
        raise QuarterEvidenceError("MT5_QUARTER_SCOPE_INVALID")
    if year not in (2023, 2024, 2025, 2026) or quarter not in (1, 2, 3, 4):
        raise QuarterEvidenceError("MT5_QUARTER_SCOPE_INVALID")
    first = 3 * (quarter - 1) + 1
    last = 10 if (year, quarter) == (2026, 4) else first + 2
    return range(first, last + 1)


def _bounds(year: int, month: int):
    start = datetime(year, month, 1)
    end = datetime(year + 1, 1, 1) if month == 12 else datetime(year, month + 1, 1)
    return start, end


def analyze(raw: bytes, windows: bytes, marker: bytes, *, year: int, quarter: int):
    """Require exactly all monthly USD/EUR windows, no inferred empty days."""
    months = _months(year, quarter)
    if marker != MARKER:
        raise QuarterEvidenceError("MT5_QUARTER_NOT_COMPLETED")
    checks = _rows(windows, WINDOWS_HEADER, max_size=32_000, max_rows=8)
    events = _rows(raw, RAW_HEADER, max_size=8_000_000, max_rows=30000)
    expected = {(month, currency) for month in months for currency in ("USD", "EUR")}
    seen_windows = {}
    for check in checks:
        if check["year"] != str(year) or check["quarter"] != str(quarter):
            raise QuarterEvidenceError("MT5_QUARTER_WINDOW_SCOPE_MISMATCH")
        month = _integer(check["month"], minimum=1)
        key = (month, check["source_currency"])
        if key not in expected or key in seen_windows:
            raise QuarterEvidenceError("MT5_QUARTER_WINDOW_UNEXPECTED_OR_DUPLICATE")
        start, end = _bounds(year, month)
        if (_clock(check["range_start_server"]) != start
            or _clock(check["range_end_server"]) != end):
            raise QuarterEvidenceError("MT5_QUARTER_WINDOW_BOUNDS_INVALID")
        count = _integer(check["returned_count"], minimum=1)
        if check["error_code"] != "0":
            raise QuarterEvidenceError("MT5_QUARTER_WINDOW_API_FAILURE")
        seen_windows[key] = count
    if set(seen_windows) != expected:
        raise QuarterEvidenceError("MT5_QUARTER_WINDOW_MISSING")

    actual = {key: 0 for key in expected}
    high = {"USD": 0, "EUR": 0}
    untimed = 0
    seen_values = set()
    for item in events:
        if (item["schema_version"] != "1"
            or item["year"] != str(year)
            or item["quarter"] != str(quarter)):
            raise QuarterEvidenceError("MT5_QUARTER_EVENT_SCOPE_MISMATCH")
        month = _integer(item["month"], minimum=1)
        currency = item["source_currency"]
        key = (month, currency)
        if key not in expected:
            raise QuarterEvidenceError("MT5_QUARTER_EVENT_WINDOW_UNEXPECTED")
        identity = (currency, _integer(item["value_id"], minimum=1))
        _integer(item["event_id"], minimum=1)
        if identity in seen_values:
            raise QuarterEvidenceError("MT5_QUARTER_DUPLICATE_VALUE_ID")
        seen_values.add(identity)
        start, end = _bounds(year, month)
        if not start <= _clock(item["server_time"]) < end:
            raise QuarterEvidenceError("MT5_QUARTER_EVENT_OUTSIDE_WINDOW")
        if item["importance_code"] not in ("0", "1", "2", "3"):
            raise QuarterEvidenceError("MT5_QUARTER_IMPORTANCE_UNVERIFIED")
        if item["time_mode_code"] not in ("0", "1", "2", "3"):
            raise QuarterEvidenceError("MT5_QUARTER_TIME_MODE_UNVERIFIED")
        if (not item["event_name"].strip()
            or len(item["event_name"]) > 300
            or len(item["event_code"]) > 200):
            raise QuarterEvidenceError("MT5_QUARTER_EVENT_METADATA_INVALID")
        actual[key] += 1
        high[currency] += item["importance_code"] == "3"
        untimed += item["time_mode_code"] != "0"
    if actual != seen_windows:
        raise QuarterEvidenceError("MT5_QUARTER_QUERY_COUNTS_MISMATCH")

    return {
        "schema": "ALGIN_MT5_QUARTER_RAW_EVIDENCE_V1",
        "source": "MT5_NATIVE_ECONOMIC_CALENDAR_METAQUOTES_DEMO",
        "research_only": True,
        "year": year, "quarter": quarter,
        "range_start_server": _bounds(year, min(months))[0].strftime(STAMP),
        "range_end_exclusive_server": _bounds(year, max(months))[1].strftime(STAMP),
        "months": list(months),
        "monthly_currency_counts": [
            {"month": m, "currency": c, "count": actual[(m, c)]}
            for m in months for c in ("USD", "EUR")
        ],
        "total_events": len(events),
        "high_importance_counts": high,
        "untimed_event_count": untimed,
        "raw_sha256": sha256(raw).hexdigest(),
        "windows_sha256": sha256(windows).hexdigest(),
        "marker_sha256": sha256(marker).hexdigest(),
        "all_expected_month_currency_windows_completed": True,
        "utc_normalization_verified": False,
        "historic_as_known_then_verified": False,
        "full_2023_2026_calendar_complete": False,
        "net_pnl_backtest_permitted": False,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw", type=Path, required=True)
    parser.add_argument("--windows", type=Path, required=True)
    parser.add_argument("--marker", type=Path, required=True)
    parser.add_argument("--year", type=int, required=True)
    parser.add_argument("--quarter", type=int, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    report = analyze(args.raw.read_bytes(), args.windows.read_bytes(),
                     args.marker.read_bytes(), year=args.year, quarter=args.quarter)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf-8") as target:
        json.dump(report, target, indent=2, sort_keys=True)
        target.write("\n")
    print("ALGIN_MT5_QUARTER_VALIDATED_RESEARCH_ONLY " + json.dumps({
        "year": args.year, "quarter": args.quarter,
        "total_events": report["total_events"],
        "utc_verified": False, "backtest_permitted": False,
    }, sort_keys=True), flush=True)


if __name__ == "__main__":
    try:
        main()
    except (QuarterEvidenceError, OSError) as exc:
        message = str(exc) if isinstance(exc, QuarterEvidenceError) else "MT5_QUARTER_FILES_UNAVAILABLE"
        raise SystemExit("ALGIN_MT5_QUARTER_FAILED: " + message) from None
