"""Verify cross-DST MT5 trade-server clocks against archived official BLS UTC.

This validates *eight named release instants*, not every historic server hour.
Only research evidence is emitted; never enables news filtering or net backtest.
"""
from __future__ import annotations

import argparse
import csv
from datetime import date, datetime, timedelta
from hashlib import sha256
from pathlib import Path
import json
import sys

from analytics.historical_official_bls_probe import parse_bls_year, source_url
from analytics.mt5_calendar_raw_probe import _positive_id, _server_clock
from analytics.mt5_calendar_utc_probe import (
    Mt5UtcCalibrationError, _utc_instant, _write_new, verify_bls_snapshot,
)


DST_MARKER = b"ALGIN_MT5_DST_ANCHORS_COMPLETE_V1\n"
HEADER = (
    "schema_version", "window_server_date", "source_currency", "value_id",
    "event_id", "server_time", "time_mode_code", "event_code", "event_name",
)
# Date, exact MT5 code, and independent BLS title prefix.
ANCHORS_2023 = (
    ("2023-03-10", "nonfarm-payrolls", "Employment Situation for "),
    ("2023-03-14", "consumer-price-index-mm", "Consumer Price Index for "),
    ("2023-03-15", "producer-price-index-mm", "Producer Price Index for "),
    ("2023-04-07", "nonfarm-payrolls", "Employment Situation for "),
    ("2023-10-06", "nonfarm-payrolls", "Employment Situation for "),
    ("2023-10-12", "consumer-price-index-mm", "Consumer Price Index for "),
    ("2023-11-03", "nonfarm-payrolls", "Employment Situation for "),
    ("2023-11-14", "consumer-price-index-mm", "Consumer Price Index for "),
)


def analyze_dst(raw: bytes, marker: bytes, official: list[dict], *, mt5_raw_sha256: str,
                bls_snapshot_sha256: str):
    if marker != DST_MARKER:
        raise Mt5UtcCalibrationError("MT5_DST_EXPORT_INCOMPLETE")
    if not isinstance(raw, bytes) or not 0 < len(raw) <= 100_000:
        raise Mt5UtcCalibrationError("MT5_DST_EXPORT_SIZE_INVALID")
    if sha256(raw).hexdigest() != mt5_raw_sha256:
        raise Mt5UtcCalibrationError("MT5_DST_RAW_SHA256_MISMATCH")
    try:
        records = list(csv.DictReader(raw.decode("utf-8-sig").splitlines(), strict=True))
    except (UnicodeDecodeError, csv.Error) as exc:
        raise Mt5UtcCalibrationError("MT5_DST_CSV_INVALID") from exc
    if len(records) != len(ANCHORS_2023):
        raise Mt5UtcCalibrationError("MT5_DST_ANCHOR_COUNT_MISMATCH")
    # Header verified separately even if no rows; reject additions and omissions.
    try:
        observed_header = next(csv.reader(raw.decode("utf-8-sig").splitlines()))
    except (UnicodeDecodeError, csv.Error, StopIteration) as exc:
        raise Mt5UtcCalibrationError("MT5_DST_SCHEMA_INVALID") from exc
    if observed_header != list(HEADER):
        raise Mt5UtcCalibrationError("MT5_DST_SCHEMA_INVALID")
    verified = []
    ids = set()
    for row, (day, code, title_prefix) in zip(records, ANCHORS_2023):
        if None in row or any(value is None for value in row.values()):
            raise Mt5UtcCalibrationError("MT5_DST_CSV_MALFORMED")
        expected = date.fromisoformat(day)
        when = _server_clock(row["server_time"])
        if (row["schema_version"] != "1" or row["source_currency"] != "USD" or
                row["event_code"] != code or row["time_mode_code"] != "0" or
                row["window_server_date"] != expected.strftime("%Y.%m.%d") or
                when.date() != expected):
            raise Mt5UtcCalibrationError("MT5_DST_ANCHOR_IDENTITY_INVALID")
        identity = _positive_id(row["value_id"])
        _positive_id(row["event_id"])
        if identity in ids:
            raise Mt5UtcCalibrationError("MT5_DST_ANCHOR_DUPLICATE")
        ids.add(identity)
        relevant = [event for event in official if event.get("source") == source_url(2023)
                    and event.get("title", "").startswith(title_prefix)
                    and _utc_instant(event["time_utc"]).date() == expected]
        if len(relevant) != 1:
            raise Mt5UtcCalibrationError("BLS_DST_ANCHOR_MISSING_OR_AMBIGUOUS:" + day)
        official_utc = _utc_instant(relevant[0]["time_utc"])
        delta_seconds = int((when - official_utc.replace(tzinfo=None)).total_seconds())
        if abs(delta_seconds) > 14 * 3600 or delta_seconds % 3600:
            raise Mt5UtcCalibrationError("MT5_DST_ANCHOR_OFFSET_INVALID:" + day)
        verified.append({
            "date": day, "mt5_code": code, "value_id": row["value_id"],
            "server_time": row["server_time"],
            "official_bls_title": relevant[0]["title"],
            "utc": official_utc.isoformat().replace("+00:00", "Z"),
            "server_minus_utc_seconds": delta_seconds,
        })
    return {
        "schema": "CATEGORY30_MT5_CROSS_DST_2023_PILOT_V1",
        "research_only": True,
        "mt5_raw_sha256": mt5_raw_sha256,
        "bls_snapshot_sha256": bls_snapshot_sha256,
        "bls_source": source_url(2023),
        "observed_anchor_count": len(verified),
        "anchors": verified,
        "observed_offset_seconds_by_day": {
            event["date"]: event["server_minus_utc_seconds"] for event in verified
        },
        "historical_server_timezone_rule_2023_2026_verified": False,
        "historical_as_known_then_verified": False,
        "net_pnl_backtest_permitted": False,
        "blocking_reasons": [
            "MT5_SERVER_TIMEZONE_TRANSITION_INSTANTS_NOT_ATTESTED",
            "2024_TO_2026_DST_CROSS_CHECK_NOT_COMPLETED",
            "MT5_HISTORICAL_EUR_USD_NEWS_COMPLETENESS_NOT_ATTESTED",
            "AS_KNOWN_THEN_SCHEDULE_NOT_ATTESTED",
        ],
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", required=True, type=Path)
    parser.add_argument("--marker", required=True, type=Path)
    parser.add_argument("--bls-input", required=True, type=Path)
    parser.add_argument("--expected-bls-sha256", required=True)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args(argv)
    bls = args.bls_input.read_bytes()
    verified_hash = verify_bls_snapshot(bls, args.expected_bls_sha256)
    events, _ = parse_bls_year(bls, 2023)
    mt5 = args.csv.read_bytes()
    report = analyze_dst(mt5, args.marker.read_bytes(), events,
                         mt5_raw_sha256=sha256(mt5).hexdigest(),
                         bls_snapshot_sha256=verified_hash)
    _write_new(args.output, (json.dumps(report, sort_keys=True, indent=2) + "\n").encode())
    print("MT5_CROSS_DST_2023_ANCHORS " + json.dumps({
        "anchors": report["observed_anchor_count"],
        "offsets_by_day": report["observed_offset_seconds_by_day"],
        "backtest_permitted": False,
    }, sort_keys=True), flush=True)


if __name__ == "__main__":
    try:
        main()
    except (Mt5UtcCalibrationError, ValueError, OSError) as exc:
        print("MT5_DST_PROBE_FAILED: " + str(exc), file=sys.stderr, flush=True)
        raise SystemExit(1) from None
