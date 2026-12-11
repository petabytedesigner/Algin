"""Validate a bounded MT5 calendar CSV without inventing historical UTC offsets.

Research only. A successful report does NOT establish news completeness,
point-in-time availability, tradeability, or backtest profitability.
"""
from __future__ import annotations

import argparse
import csv
from datetime import datetime, timedelta
import hashlib
import json
from pathlib import Path


HEADER = (
    "schema_version", "source_currency", "value_id", "event_id",
    "server_time", "importance_code", "time_mode_code", "event_code", "event_name",
)
MARKER = b"ALGIN_MT5_CALENDAR_EXPORT_COMPLETE_V1\n"
MAX_BYTES = 8_000_000
MAX_ROWS = 100_000
SERVER_CLOCK_FORMAT = "%Y.%m.%d %H:%M:%S"


class Mt5CalendarEvidenceError(ValueError):
    """The raw MT5 export cannot be accepted, even as preliminary evidence."""


def _server_clock(value: str) -> datetime:
    try:
        parsed = datetime.strptime(value, SERVER_CLOCK_FORMAT)
    except (TypeError, ValueError) as exc:
        raise Mt5CalendarEvidenceError("MT5_SERVER_CLOCK_INVALID") from exc
    if parsed.strftime(SERVER_CLOCK_FORMAT) != value or parsed.tzinfo is not None:
        raise Mt5CalendarEvidenceError("MT5_SERVER_CLOCK_INVALID")
    return parsed


def _positive_id(value: str) -> int:
    if not value or not value.isascii() or not value.isdecimal():
        raise Mt5CalendarEvidenceError("MT5_EVENT_ID_INVALID")
    number = int(value)
    if number <= 0:
        raise Mt5CalendarEvidenceError("MT5_EVENT_ID_INVALID")
    return number


def analyze(raw: bytes, marker: bytes, *, start: str, end: str) -> dict:
    """Fail closed on malformed, partial or unmarked MT5 exports."""
    if marker != MARKER:
        raise Mt5CalendarEvidenceError("MT5_EXPORT_NOT_COMPLETED")
    if not isinstance(raw, bytes) or not 0 < len(raw) <= MAX_BYTES:
        raise Mt5CalendarEvidenceError("MT5_EXPORT_SIZE_INVALID")
    beginning, ending = _server_clock(start), _server_clock(end)
    if not beginning < ending or ending - beginning > timedelta(days=32):
        raise Mt5CalendarEvidenceError("MT5_RANGE_INVALID")
    try:
        decoded = raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise Mt5CalendarEvidenceError("MT5_EXPORT_ENCODING_INVALID") from exc
    reader = csv.DictReader(decoded.splitlines(), strict=True)
    if reader.fieldnames != list(HEADER):
        raise Mt5CalendarEvidenceError("MT5_EXPORT_SCHEMA_INVALID")
    counts = {"USD": 0, "EUR": 0}
    high_importance = {"USD": 0, "EUR": 0}
    untimed = 0
    seen = set()
    try:
        for index, record in enumerate(reader, start=1):
            if index > MAX_ROWS or None in record or any(value is None for value in record.values()):
                raise Mt5CalendarEvidenceError("MT5_EXPORT_ROW_MALFORMED")
            if record["schema_version"] != "1":
                raise Mt5CalendarEvidenceError("MT5_EXPORT_SCHEMA_VERSION_UNKNOWN")
            currency = record["source_currency"]
            if currency not in counts:
                raise Mt5CalendarEvidenceError("MT5_EXPORT_CURRENCY_UNEXPECTED")
            identity = (currency, _positive_id(record["value_id"]))
            _positive_id(record["event_id"])
            if identity in seen:
                raise Mt5CalendarEvidenceError("MT5_EXPORT_DUPLICATE_VALUE")
            seen.add(identity)
            server_time = _server_clock(record["server_time"])
            if not beginning <= server_time < ending:
                raise Mt5CalendarEvidenceError("MT5_EXPORT_TIME_OUT_OF_RANGE")
            if record["importance_code"] not in ("0", "1", "2", "3"):
                raise Mt5CalendarEvidenceError("MT5_EXPORT_IMPORTANCE_UNKNOWN")
            if record["time_mode_code"] not in ("0", "1", "2", "3"):
                raise Mt5CalendarEvidenceError("MT5_EXPORT_TIME_MODE_UNKNOWN")
            if not 0 < len(record["event_name"]) <= 300:
                raise Mt5CalendarEvidenceError("MT5_EXPORT_EVENT_NAME_INVALID")
            if len(record["event_code"]) > 200:
                raise Mt5CalendarEvidenceError("MT5_EXPORT_EVENT_CODE_INVALID")
            counts[currency] += 1
            high_importance[currency] += record["importance_code"] == "3"
            untimed += record["time_mode_code"] != "0"
    except csv.Error as exc:
        raise Mt5CalendarEvidenceError("MT5_EXPORT_CSV_INVALID") from exc
    if not all(counts.values()):
        raise Mt5CalendarEvidenceError("MT5_EXPORT_BOTH_CURRENCIES_REQUIRED")
    return {
        "schema": "CATEGORY30_MT5_RAW_PILOT_V1",
        "research_only": True,
        "source": "MT5_NATIVE_ECONOMIC_CALENDAR",
        "raw_sha256": hashlib.sha256(raw).hexdigest(),
        "raw_bytes": len(raw),
        "server_time_start": start,
        "server_time_end_exclusive": end,
        "currencies": counts,
        "high_importance_counts": high_importance,
        "non_exact_time_mode_count": untimed,
        "historical_server_to_utc_offsets_verified": False,
        "historical_as_known_then_verified": False,
        "historical_eur_usd_news_completeness_attested": False,
        "net_pnl_backtest_permitted": False,
        "blocking_reasons": [
            "MT5_HISTORICAL_SERVER_TIME_NOT_YET_NORMALIZED_TO_UTC",
            "MT5_HISTORICAL_NEWS_COMPLETENESS_NOT_ATTESTED",
            "AS_KNOWN_THEN_SCHEDULE_NOT_ATTESTED",
            "BROKER_EXECUTION_AND_COSTS_NOT_ATTESTED",
        ],
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", required=True, type=Path)
    parser.add_argument("--marker", required=True, type=Path)
    parser.add_argument("--from-server", default="2023.01.01 00:00:00")
    parser.add_argument("--to-server", default="2023.02.01 00:00:00")
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args(argv)
    report = analyze(args.csv.read_bytes(), args.marker.read_bytes(),
                     start=args.from_server, end=args.to_server)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf-8") as target:
        json.dump(report, target, indent=2, sort_keys=True)
        target.write("\n")
    print("CATEGORY30_MT5_RAW_RESEARCH_ONLY " + json.dumps({
        "currencies": report["currencies"],
        "utc_verified": False,
        "backtest_permitted": False,
    }, sort_keys=True), flush=True)


if __name__ == "__main__":
    try:
        main()
    except (Mt5CalendarEvidenceError, OSError) as exc:
        parser_error = str(exc) if isinstance(exc, Mt5CalendarEvidenceError) else "MT5_EXPORT_FILES_UNAVAILABLE"
        raise SystemExit("CATEGORY30_MT5_RAW_FAILED: " + parser_error) from None
