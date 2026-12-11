"""Cross-check MT5 server-clock events against official BLS UTC releases.

Research only: official anchors establish a *candidate* January 2023 offset,
not an attested broker timezone rule for 2023-2026 or backtest news clearance.
"""
from __future__ import annotations

import argparse
import csv
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from io import StringIO
import json
import os
from pathlib import Path
import sys

from analytics.historical_official_bls_probe import (
    SourceEvidenceError, parse_bls_year, source_url,
)
from analytics.mt5_calendar_raw_probe import (
    HEADER, Mt5CalendarEvidenceError, _server_clock, analyze,
)


# Match by exact MT5 event code and official agency title prefix, NOT fuzzy text.
# These four *distinct dates* span Jan 6 through Jan 31, 2023.
ANCHORS = {
    "nonfarm-payrolls": "Employment Situation for ",
    "consumer-price-index-mm": "Consumer Price Index for ",
    "producer-price-index-mm": "Producer Price Index for ",
    "employment-cost-index-qq": "Employment Cost Index for ",
}
START = "2023.01.01 00:00:00"
END = "2023.02.01 00:00:00"


class Mt5UtcCalibrationError(ValueError):
    """Insufficient independent evidence for a candidate UTC mapping."""


def verify_bls_snapshot(raw: bytes, expected_sha256: str) -> str:
    """Reject an altered official source snapshot before deriving UTC anchors."""
    if not isinstance(expected_sha256, str) or len(expected_sha256) != 64 or any(
        c not in "0123456789abcdef" for c in expected_sha256
    ):
        raise Mt5UtcCalibrationError("BLS_PINNED_SHA256_INVALID")
    actual = sha256(raw).hexdigest()
    if actual != expected_sha256:
        raise Mt5UtcCalibrationError("BLS_PINNED_SHA256_MISMATCH")
    return actual


def _utc_instant(value: str) -> datetime:
    try:
        instant = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise Mt5UtcCalibrationError("OFFICIAL_BLS_UTC_INVALID") from exc
    if instant.utcoffset() != timedelta(0):
        raise Mt5UtcCalibrationError("OFFICIAL_BLS_UTC_INVALID")
    return instant.astimezone(timezone.utc)


def calibrate(mt5_raw: bytes, marker: bytes, bls_events: list[dict], *, bls_snapshot_sha256: str):
    """Return explicitly provisional UTC candidates with independent anchors."""
    raw_report = analyze(mt5_raw, marker, start=START, end=END)
    if not isinstance(bls_snapshot_sha256, str) or len(bls_snapshot_sha256) != 64 or any(
        c not in "0123456789abcdef" for c in bls_snapshot_sha256
    ):
        raise Mt5UtcCalibrationError("BLS_SNAPSHOT_HASH_INVALID")
    rows = list(csv.DictReader(mt5_raw.decode("utf-8-sig").splitlines()))
    matches = []
    for mt5_code, bls_prefix in ANCHORS.items():
        local_matches = [row for row in rows if row["source_currency"] == "USD"
                         and row["event_code"] == mt5_code and row["time_mode_code"] == "0"]
        official_matches = [event for event in bls_events if
                            event.get("source") == source_url(2023) and
                            event.get("title", "").startswith(bls_prefix) and
                            _utc_instant(event["time_utc"]).month == 1 and
                            _utc_instant(event["time_utc"]).year == 2023]
        if len(local_matches) != 1 or len(official_matches) != 1:
            raise Mt5UtcCalibrationError("MT5_BLS_ANCHOR_MISSING_OR_AMBIGUOUS:" + mt5_code)
        row, official = local_matches[0], official_matches[0]
        server = _server_clock(row["server_time"])
        instant = _utc_instant(official["time_utc"])
        offset = int((server - instant.replace(tzinfo=None)).total_seconds())
        if not -14 * 3600 <= offset <= 14 * 3600 or offset % 3600:
            raise Mt5UtcCalibrationError("MT5_BLS_ANCHOR_OFFSET_INVALID:" + mt5_code)
        matches.append({
            "mt5_event_code": mt5_code,
            "mt5_value_id": row["value_id"],
            "mt5_server_time": row["server_time"],
            "bls_title": official["title"],
            "bls_utc": instant.isoformat().replace("+00:00", "Z"),
            "server_minus_utc_seconds": offset,
        })
    offsets = {match["server_minus_utc_seconds"] for match in matches}
    if len(offsets) != 1 or len({match["bls_utc"][:10] for match in matches}) != len(matches):
        raise Mt5UtcCalibrationError("MT5_BLS_ANCHOR_OFFSETS_CONFLICT")
    offset = offsets.pop()
    anchor_ids = {match["mt5_value_id"] for match in matches}
    candidate_count = 0
    untimed_count = 0
    out = StringIO(newline="")
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow((*HEADER, "candidate_utc", "utc_evidence_status"))
    for row in rows:
        if row["time_mode_code"] != "0":
            candidate_utc, evidence = "", "NON_EXACT_EVENT_TIME_NO_UTC"
            untimed_count += 1
        else:
            provisional = (_server_clock(row["server_time"]) - timedelta(seconds=offset))
            candidate_utc = provisional.isoformat(timespec="seconds") + "Z"
            evidence = ("DIRECT_BLS_ANCHOR" if row["source_currency"] == "USD"
                        and row["value_id"] in anchor_ids else "PROVISIONAL_INFERRED_OFFSET")
            candidate_count += 1
        writer.writerow([*(row[name] for name in HEADER), candidate_utc, evidence])
    report = {
        "schema": "CATEGORY30_MT5_BLS_UTC_ANCHOR_PILOT_V1",
        "research_only": True,
        "mt5_raw_sha256": raw_report["raw_sha256"],
        "bls_source": source_url(2023),
        "bls_snapshot_sha256": bls_snapshot_sha256,
        "anchor_count": len(matches),
        "anchors": matches,
        "candidate_server_minus_utc_seconds_jan2023": offset,
        "utc_candidate_row_count": candidate_count,
        "non_exact_time_rows_without_utc": untimed_count,
        "january_offset_is_independently_correlated": True,
        "historical_server_timezone_rule_2023_2026_verified": False,
        "historical_as_known_then_verified": False,
        "historical_eur_usd_news_completeness_attested": False,
        "net_pnl_backtest_permitted": False,
        "blocking_reasons": [
            "MT5_BROKER_HISTORICAL_TIMEZONE_RULE_NOT_ATTESTED",
            "MT5_CROSS_DST_MONTHS_NOT_YET_CHECKED",
            "MT5_JAN2023_NONANCHOR_UTC_IS_PROVISIONAL",
            "MT5_HISTORICAL_NEWS_COMPLETENESS_NOT_ATTESTED",
            "AS_KNOWN_THEN_SCHEDULE_NOT_ATTESTED",
        ],
    }
    return report, out.getvalue().encode("utf-8")


def _write_new(path: Path, raw: bytes):
    if path.exists() or path.is_symlink():
        raise Mt5UtcCalibrationError("MT5_UTC_OUTPUT_ALREADY_EXISTS")
    path.parent.mkdir(parents=True, exist_ok=True)
    with os.fdopen(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "wb") as target:
        target.write(raw)
        target.flush()
        os.fsync(target.fileno())


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", required=True, type=Path)
    parser.add_argument("--marker", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--candidate-csv", required=True, type=Path)
    parser.add_argument("--bls-snapshot", required=True, type=Path)
    parser.add_argument("--bls-input", required=True, type=Path)
    parser.add_argument("--expected-bls-sha256", required=True)
    args = parser.parse_args(argv)
    raw_bls = args.bls_input.read_bytes()
    digest = verify_bls_snapshot(raw_bls, args.expected_bls_sha256)
    bls_events, _ = parse_bls_year(raw_bls, 2023)
    report, candidate = calibrate(
        args.csv.read_bytes(), args.marker.read_bytes(), bls_events,
        bls_snapshot_sha256=digest,
    )
    _write_new(args.bls_snapshot, raw_bls)
    _write_new(args.candidate_csv, candidate)
    _write_new(args.output, (json.dumps(report, sort_keys=True, indent=2) + "\n").encode())
    print("MT5_BLS_UTC_CANDIDATE_RESEARCH_ONLY " + json.dumps({
        "anchors": report["anchor_count"],
        "server_minus_utc_seconds": report["candidate_server_minus_utc_seconds_jan2023"],
        "whole_period_timezone_verified": False,
        "backtest_permitted": False,
    }, sort_keys=True), flush=True)


if __name__ == "__main__":
    try:
        main()
    except (Mt5UtcCalibrationError, Mt5CalendarEvidenceError, SourceEvidenceError,
            OSError, ValueError) as exc:
        print("MT5_BLS_UTC_PROBE_FAILED: " + str(exc), file=sys.stderr, flush=True)
        raise SystemExit(1) from None
