"""Read-only Nov 2025 MT5 server-clock anomaly audit against pinned official BLS.

No inferred timezone policy, historical news completeness, or trade execution.
"""
from __future__ import annotations

import argparse
from collections import Counter
import csv
from hashlib import sha256
import json
from pathlib import Path
import sys

from analytics.historical_official_bls_probe import parse_bls_year, source_url
from analytics.mt5_calendar_dst_probe import HEADER
from analytics.mt5_calendar_raw_probe import _positive_id, _server_clock
from analytics.mt5_calendar_utc_probe import (
    Mt5UtcCalibrationError, _utc_instant, _write_new, verify_bls_snapshot,
)


MARKER = b"ALGIN_MT5_NOV2025_COMPLETE_V1\n"
NOV_HEADER = (*HEADER, "anchor_status", "source_day_event_codes")
ANCHORS = (
    ("2025-10-24", "consumer-price-index-mm", "Consumer Price Index for "),
    ("2025-11-20", "nonfarm-payrolls", "Employment Situation for "),
    ("2025-11-25", "producer-price-index-mm", "Producer Price Index for "),
    ("2025-12-16", "nonfarm-payrolls", "Employment Situation for "),
    ("2025-12-18", "consumer-price-index-mm", "Consumer Price Index for "),
)
DEC18_DAY = "2025-12-18"


def analyze_dec18_candidates(raw: bytes, anchor_report: dict):
    """Attest CPI-related metadata; never equate a plausible code to CPI m/m."""
    if not isinstance(raw, bytes) or not 0 < len(raw) <= 60_000:
        raise Mt5UtcCalibrationError("MT5_DEC18_CPI_CANDIDATE_SIZE_INVALID")
    try:
        reader = csv.DictReader(raw.decode("utf-8-sig").splitlines(), strict=True)
        if reader.fieldnames != list(HEADER):
            raise Mt5UtcCalibrationError("MT5_DEC18_CPI_CANDIDATE_SCHEMA_INVALID")
        rows = list(reader)
    except (UnicodeDecodeError, csv.Error) as exc:
        raise Mt5UtcCalibrationError("MT5_DEC18_CPI_CANDIDATE_CSV_INVALID") from exc
    if not 0 < len(rows) <= 30:
        raise Mt5UtcCalibrationError("MT5_DEC18_CPI_CANDIDATE_COUNT_INVALID")
    anchor = next((e for e in anchor_report["anchors"] if e["day"] == DEC18_DAY), None)
    if anchor is None:
        raise Mt5UtcCalibrationError("MT5_DEC18_CPI_ANCHOR_UNAVAILABLE")
    official = _utc_instant(anchor["official_bls_utc"])
    inventory = Counter(anchor.get("source_day_event_codes", []))
    seen = set()
    candidates = []
    for row in rows:
        if None in row or any(value is None for value in row.values()):
            raise Mt5UtcCalibrationError("MT5_DEC18_CPI_CANDIDATE_MALFORMED")
        code = row["event_code"]
        if (row["schema_version"] != "1" or row["source_currency"] != "USD" or
                row["window_server_date"] != "2025.12.18" or
                not ("consumer-price" in code or "cpi" in code)):
            raise Mt5UtcCalibrationError("MT5_DEC18_CPI_CANDIDATE_IDENTITY_INVALID")
        value_id = _positive_id(row["value_id"])
        _positive_id(row["event_id"])
        if value_id in seen:
            raise Mt5UtcCalibrationError("MT5_DEC18_CPI_CANDIDATE_DUPLICATE")
        seen.add(value_id)
        if inventory:
            inventory[code] -= 1
            if inventory[code] < 0:
                raise Mt5UtcCalibrationError("MT5_DEC18_CPI_CANDIDATE_NOT_IN_SOURCE_INVENTORY")
        if not 0 < len(row["event_name"]) <= 200:
            raise Mt5UtcCalibrationError("MT5_DEC18_CPI_CANDIDATE_NAME_INVALID")
        if row["time_mode_code"] not in ("0", "1", "2", "3"):
            raise Mt5UtcCalibrationError("MT5_DEC18_CPI_CANDIDATE_TIME_MODE_INVALID")
        server = _server_clock(row["server_time"])
        if server.strftime("%Y-%m-%d") != DEC18_DAY:
            raise Mt5UtcCalibrationError("MT5_DEC18_CPI_CANDIDATE_TIME_DATE_INVALID")
        release_delta = None
        if row["time_mode_code"] == "0":
            # CPI-related event names may cover *different releases* on the
            # same day (e.g. Cleveland Fed Median CPI at 18:00 server time).
            # Measure temporal distance to official BLS CPI, never presume
            # that every candidate is the same scheduled release or timezone.
            release_delta = int((server - official.replace(tzinfo=None)).total_seconds())
        candidates.append({
            "event_code": code, "event_name": row["event_name"],
            "event_id": row["event_id"], "value_id": row["value_id"],
            "mt5_time_mode_code": row["time_mode_code"],
            "mt5_server_time": row["server_time"],
            "difference_from_official_bls_cpi_utc_seconds_not_timezone": release_delta,
            "identity_as_cpi_mm_certified": False,
        })
    return candidates


def analyze_nov2025(raw: bytes, marker: bytes, bls_events: list[dict], *, bls_sha: str):
    if marker != MARKER:
        raise Mt5UtcCalibrationError("MT5_NOV2025_COMPLETION_MISSING")
    if not isinstance(raw, bytes) or not 0 < len(raw) <= 40_000:
        raise Mt5UtcCalibrationError("MT5_NOV2025_CSV_SIZE_INVALID")
    try:
        reader = csv.DictReader(raw.decode("utf-8-sig").splitlines(), strict=True)
        if reader.fieldnames != list(NOV_HEADER):
            raise Mt5UtcCalibrationError("MT5_NOV2025_SCHEMA_INVALID")
        rows = list(reader)
    except (UnicodeDecodeError, csv.Error) as exc:
        raise Mt5UtcCalibrationError("MT5_NOV2025_CSV_INVALID") from exc
    if len(rows) != len(ANCHORS):
        raise Mt5UtcCalibrationError("MT5_NOV2025_ANCHOR_COUNT_INVALID")
    seen_ids = set()
    matched = []
    absent_days = []
    for row, (day, code, prefix) in zip(rows, ANCHORS):
        if None in row or any(value is None for value in row.values()):
            raise Mt5UtcCalibrationError("MT5_NOV2025_MALFORMED_ROW")
        if (row["schema_version"] != "1" or row["source_currency"] != "USD" or
                row["event_code"] != code or
                row["window_server_date"] != day.replace("-", ".")):
            raise Mt5UtcCalibrationError("MT5_NOV2025_ROW_IDENTITY_INVALID:" + day)
        official = [e for e in bls_events
                    if e.get("source") == source_url(2025) and
                    e.get("title", "").startswith(prefix) and
                    _utc_instant(e["time_utc"]).strftime("%Y-%m-%d") == day]
        if len(official) != 1:
            raise Mt5UtcCalibrationError("MT5_NOV2025_BLS_ANCHOR_NOT_UNIQUE:" + day)
        utc = _utc_instant(official[0]["time_utc"])
        if row["anchor_status"] == "CODE_ABSENT":
            if any(row[field] != "" for field in (
                "value_id", "event_id", "server_time", "time_mode_code", "event_name",
            )):
                raise Mt5UtcCalibrationError("MT5_NOV2025_ABSENT_ROW_HAS_FABRICATED_VALUES:" + day)
            inventory = row["source_day_event_codes"]
            if not 0 < len(inventory) <= 6000 or any(c in inventory for c in "\r\n,"):
                raise Mt5UtcCalibrationError("MT5_NOV2025_DAY_CODE_INVENTORY_INVALID:" + day)
            codes = inventory.split(";")
            if not 0 < len(codes) <= 500 or any(not code or len(code) > 120 for code in codes):
                raise Mt5UtcCalibrationError("MT5_NOV2025_DAY_CODE_INVENTORY_INVALID:" + day)
            if code in codes:
                raise Mt5UtcCalibrationError("MT5_NOV2025_ABSENT_ROW_CONTRADICTED:" + day)
            absent_days.append(day)
            matched.append({
                "day": day, "event_code": code,
                "mt5_source_status": "CODE_ABSENT_FROM_NONEMPTY_DAY",
                "source_day_event_count": len(codes),
                "source_day_event_codes": codes,
                "heuristic_cpi_related_codes": [
                    item for item in codes if "cpi" in item.lower() or "consumer" in item.lower()
                ],
                "official_bls_title": official[0]["title"],
                "official_bls_utc": utc.isoformat().replace("+00:00", "Z"),
                "mt5_server_time": None, "server_minus_utc_seconds": None,
            })
            continue
        if (row["anchor_status"] != "FOUND" or row["time_mode_code"] != "0" or
                row["source_day_event_codes"] != ""):
            raise Mt5UtcCalibrationError("MT5_NOV2025_SOURCE_STATUS_INVALID:" + day)
        server = _server_clock(row["server_time"])
        if server.strftime("%Y-%m-%d") != day:
            raise Mt5UtcCalibrationError("MT5_NOV2025_ROW_IDENTITY_INVALID:" + day)
        ident = _positive_id(row["value_id"])
        _positive_id(row["event_id"])
        if ident in seen_ids:
            raise Mt5UtcCalibrationError("MT5_NOV2025_DUPLICATE_VALUE")
        seen_ids.add(ident)
        offset = int((server - utc.replace(tzinfo=None)).total_seconds())
        if abs(offset) > 14 * 3600 or offset % 3600:
            raise Mt5UtcCalibrationError("MT5_NOV2025_OFFSET_INVALID:" + day)
        matched.append({
            "day": day, "event_code": code,
            "mt5_source_status": "FOUND",
            "mt5_server_time": row["server_time"],
            "official_bls_title": official[0]["title"],
            "official_bls_utc": utc.isoformat().replace("+00:00", "Z"),
            "server_minus_utc_seconds": offset,
            "mt5_value_id": row["value_id"],
        })
    return {
        "schema": "CATEGORY30_MT5_NOV2025_ANOMALY_RESEARCH_V1",
        "research_only": True,
        "mt5_raw_sha256": sha256(raw).hexdigest(),
        "pinned_official_bls_2025_sha256": bls_sha,
        "anchor_count": len(matched),
        "available_anchor_count": len(matched) - len(absent_days),
        "expected_code_absent_days": absent_days,
        "anchors": matched,
        "unique_observed_offsets_seconds": sorted({
            r["server_minus_utc_seconds"] for r in matched
            if r["server_minus_utc_seconds"] is not None
        }),
        "historical_broker_timezone_policy_verified": False,
        "historical_news_completeness_verified": False,
        "historical_as_known_then_verified": False,
        "news_replay_or_pnl_backtest_permitted": False,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", required=True, type=Path)
    parser.add_argument("--candidates-csv", required=True, type=Path)
    parser.add_argument("--marker", required=True, type=Path)
    parser.add_argument("--bls-input", required=True, type=Path)
    parser.add_argument("--bls-sha256", required=True)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args(argv)
    official_raw = args.bls_input.read_bytes()
    digest = verify_bls_snapshot(official_raw, args.bls_sha256)
    parsed, _ = parse_bls_year(official_raw, 2025)
    report = analyze_nov2025(args.csv.read_bytes(), args.marker.read_bytes(), parsed,
                             bls_sha=digest)
    candidates_raw = args.candidates_csv.read_bytes()
    report["dec18_candidate_csv_sha256"] = sha256(candidates_raw).hexdigest()
    report["dec18_cpi_related_candidates"] = analyze_dec18_candidates(candidates_raw, report)
    report["dec18_cpi_mm_alternative_identity_certified"] = False
    _write_new(args.output, (json.dumps(report, sort_keys=True, indent=2) + "\n").encode())
    print("MT5_NOV2025_ANOMALY_RESEARCH_ONLY " + json.dumps({
        "anchor_count": report["anchor_count"],
        "available_anchors": report["available_anchor_count"],
        "code_absent_days": report["expected_code_absent_days"],
        "unique_offsets_seconds": report["unique_observed_offsets_seconds"],
        "dec18_cpi_related_candidates": len(report["dec18_cpi_related_candidates"]),
        "backtest_permitted": False,
    }, sort_keys=True), flush=True)


if __name__ == "__main__":
    try:
        main()
    except (Mt5UtcCalibrationError, ValueError, OSError) as exc:
        print("MT5_NOV2025_PROBE_FAILED: " + str(exc), file=sys.stderr, flush=True)
        raise SystemExit(1) from None
