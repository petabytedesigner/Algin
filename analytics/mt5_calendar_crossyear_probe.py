"""Independent official UTC anchor audit for MT5 2024–2026 research windows.

Only exact BLS-matched historical USD release instants are correlated.
The result NEVER attests all calendar events or enables a trading backtest.
"""
from __future__ import annotations

import argparse
from collections import Counter
import csv
from datetime import datetime
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
import sys

from analytics.historical_official_bls_probe import parse_bls_year, source_url
from analytics.mt5_calendar_dst_probe import HEADER
from analytics.mt5_calendar_raw_probe import _positive_id, _server_clock
from analytics.mt5_calendar_utc_probe import (
    Mt5UtcCalibrationError, _utc_instant, _write_new, verify_bls_snapshot,
)


MARKER = b"ALGIN_MT5_CROSSYEAR_COMPLETE_V1\n"
BATCH_MARKER = b"ALGIN_MT5_CROSSYEAR_BATCH_COMPLETE_V1\n"
BATCH_SIZE = 5
NFP = "nonfarm-payrolls"
CPI = "consumer-price-index-mm"
ANCHORS = (
    ("2024-01-05", NFP), ("2024-03-08", NFP),
    ("2024-03-12", CPI), ("2024-04-05", NFP),
    ("2024-10-04", NFP), ("2024-11-01", NFP),
    ("2024-11-13", CPI),
    ("2025-01-10", NFP), ("2025-03-07", NFP),
    ("2025-03-12", CPI), ("2025-04-04", NFP),
    ("2025-10-24", CPI), ("2025-11-20", NFP),
    ("2026-01-09", NFP), ("2026-03-06", NFP),
    ("2026-03-11", CPI), ("2026-04-03", NFP),
    ("2026-10-02", NFP), ("2026-11-06", NFP),
    ("2026-11-10", CPI),
)
PREFIX = {NFP: "Employment Situation for ", CPI: "Consumer Price Index for "}
YEARS = (2024, 2025, 2026)


def merge_batches(batches: dict[int, tuple[bytes, bytes]]) -> bytes:
    """Combine only four independently completed, ordered MT5 source batches.

    This reconstructs CSV for correlation; the returned data is still MT5
    *server clock*, never UTC, and an internal completion marker only attests
    that the four source batch markers and schemas passed validation.
    """
    expected_batches = set(range(len(ANCHORS) // BATCH_SIZE))
    if set(batches) != expected_batches:
        raise Mt5UtcCalibrationError("MT5_CROSSYEAR_BATCH_SET_INCOMPLETE")
    out = StringIO(newline="")
    writer = csv.writer(out, lineterminator="\r\n")
    writer.writerow(HEADER)
    for batch in sorted(expected_batches):
        raw, marker = batches[batch]
        if marker != BATCH_MARKER:
            raise Mt5UtcCalibrationError("MT5_CROSSYEAR_BATCH_MARKER_MISSING:" + str(batch))
        if not isinstance(raw, bytes) or not 0 < len(raw) <= 40_000:
            raise Mt5UtcCalibrationError("MT5_CROSSYEAR_BATCH_SIZE_INVALID:" + str(batch))
        try:
            reader = csv.DictReader(raw.decode("utf-8-sig").splitlines(), strict=True)
            if reader.fieldnames != list(HEADER):
                raise Mt5UtcCalibrationError("MT5_CROSSYEAR_BATCH_SCHEMA_INVALID:" + str(batch))
            rows = list(reader)
        except (UnicodeDecodeError, csv.Error) as exc:
            raise Mt5UtcCalibrationError("MT5_CROSSYEAR_BATCH_CSV_INVALID:" + str(batch)) from exc
        if len(rows) != BATCH_SIZE:
            raise Mt5UtcCalibrationError("MT5_CROSSYEAR_BATCH_COUNT_INVALID:" + str(batch))
        for local_index, row in enumerate(rows):
            day, code = ANCHORS[batch * BATCH_SIZE + local_index]
            if None in row or any(value is None for value in row.values()):
                raise Mt5UtcCalibrationError("MT5_CROSSYEAR_BATCH_MALFORMED_ROW:" + str(batch))
            if row["window_server_date"] != day.replace("-", ".") or row["event_code"] != code:
                raise Mt5UtcCalibrationError("MT5_CROSSYEAR_BATCH_ANCHOR_MISMATCH:" + str(batch))
            writer.writerow([row[field] for field in HEADER])
    return out.getvalue().encode("utf-8")


def analyze_crossyear(raw: bytes, marker: bytes, bls_by_year: dict[int, list[dict]],
                      *, source_hashes: dict[int, str]):
    if marker != MARKER:
        raise Mt5UtcCalibrationError("MT5_CROSSYEAR_COMPLETION_MISSING")
    if not isinstance(raw, bytes) or not 0 < len(raw) <= 120_000:
        raise Mt5UtcCalibrationError("MT5_CROSSYEAR_SOURCE_SIZE_INVALID")
    try:
        reader = csv.DictReader(raw.decode("utf-8-sig").splitlines(), strict=True)
        if reader.fieldnames != list(HEADER):
            raise Mt5UtcCalibrationError("MT5_CROSSYEAR_SCHEMA_INVALID")
        rows = list(reader)
    except (UnicodeDecodeError, csv.Error) as exc:
        raise Mt5UtcCalibrationError("MT5_CROSSYEAR_CSV_INVALID") from exc
    if len(rows) != len(ANCHORS):
        raise Mt5UtcCalibrationError("MT5_CROSSYEAR_ANCHOR_COUNT_INVALID")
    if set(bls_by_year) != set(YEARS) or set(source_hashes) != set(YEARS):
        raise Mt5UtcCalibrationError("MT5_CROSSYEAR_OFFICIAL_YEAR_MISSING")
    verified = []
    identities = set()
    for row, (day, code) in zip(rows, ANCHORS):
        if None in row or any(value is None for value in row.values()):
            raise Mt5UtcCalibrationError("MT5_CROSSYEAR_MALFORMED_ROW")
        server = _server_clock(row["server_time"])
        year = int(day[:4])
        if (row["schema_version"] != "1" or row["source_currency"] != "USD" or
                row["time_mode_code"] != "0" or row["event_code"] != code or
                row["window_server_date"] != day.replace("-", ".") or
                server.strftime("%Y-%m-%d") != day):
            raise Mt5UtcCalibrationError("MT5_CROSSYEAR_ANCHOR_IDENTITY_INVALID:" + day)
        ident = _positive_id(row["value_id"])
        _positive_id(row["event_id"])
        if ident in identities:
            raise Mt5UtcCalibrationError("MT5_CROSSYEAR_DUPLICATE_VALUE")
        identities.add(ident)
        matches = [event for event in bls_by_year[year]
                   if event.get("source") == source_url(year) and
                   event.get("title", "").startswith(PREFIX[code]) and
                   _utc_instant(event["time_utc"]).strftime("%Y-%m-%d") == day]
        if len(matches) != 1:
            raise Mt5UtcCalibrationError("MT5_CROSSYEAR_OFFICIAL_ANCHOR_MISSING:" + day)
        official = _utc_instant(matches[0]["time_utc"])
        delta = int((server - official.replace(tzinfo=None)).total_seconds())
        if abs(delta) > 14 * 3600 or delta % 3600:
            raise Mt5UtcCalibrationError("MT5_CROSSYEAR_OFFSET_INVALID:" + day)
        verified.append({
            "day": day, "event_code": code, "value_id": row["value_id"],
            "mt5_server_time": row["server_time"],
            "official_utc": official.isoformat().replace("+00:00", "Z"),
            "official_bls_title": matches[0]["title"],
            "server_minus_utc_seconds": delta,
        })
    offset_counts = Counter(event["server_minus_utc_seconds"] for event in verified)
    # A plurality is a *description* of the sample, not a broker timezone rule.
    sample_mode = sorted(offset_counts, key=lambda offset: (-offset_counts[offset], offset))[0]
    offsets_uniform = len(offset_counts) == 1
    blocking_reasons = [
        "BROKER_TIMEZONE_VS_RETRIEVAL_OFFSET_SEMANTICS_UNRESOLVED",
        "MT5_BLS_ANCHORS_DO_NOT_ATTEST_ALL_EVENTS",
        "AS_KNOWN_THEN_SCHEDULE_NOT_ATTESTED",
        "BROKER_EXECUTION_COSTS_NOT_ATTESTED",
    ]
    if not offsets_uniform:
        blocking_reasons.append("MULTIPLE_HISTORICAL_MT5_BLS_OFFSETS_REQUIRE_INVESTIGATION")
    return {
        "schema": "CATEGORY30_MT5_CROSSYEAR_UTC_RESEARCH_V1",
        "research_only": True,
        "source": "PINNED_OFFICIAL_BLS_2024_2026",
        "mt5_raw_sha256": sha256(raw).hexdigest(),
        "bls_snapshot_sha256_by_year": {str(y): source_hashes[y] for y in YEARS},
        "anchor_count": len(verified),
        "anchors": verified,
        "observed_server_minus_utc_seconds_by_day": {
            event["day"]: event["server_minus_utc_seconds"] for event in verified
        },
        "observed_offsets_uniform": offsets_uniform,
        "observed_offset_mode_seconds_not_a_timezone_rule": sample_mode,
        "days_differing_from_sample_mode": [
            event["day"] for event in verified
            if event["server_minus_utc_seconds"] != sample_mode
        ],
        "historical_server_timezone_rule_2023_2026_verified": False,
        "historical_eur_usd_news_completeness_attested": False,
        "historical_as_known_then_verified": False,
        "net_pnl_backtest_permitted": False,
        "blocking_reasons": blocking_reasons,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--batch-dir", required=True, type=Path)
    parser.add_argument("--merged-csv", required=True, type=Path)
    parser.add_argument("--bls-dir", required=True, type=Path)
    parser.add_argument("--sha256-2024", required=True)
    parser.add_argument("--sha256-2025", required=True)
    parser.add_argument("--sha256-2026", required=True)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args(argv)
    batches = {}
    batch_hashes = {}
    for batch in range(len(ANCHORS) // BATCH_SIZE):
        raw = (args.batch_dir / f"algin_mt5_crossyear_batch_{batch}.csv").read_bytes()
        marker = (args.batch_dir / f"algin_mt5_crossyear_batch_{batch}.complete").read_bytes()
        batches[batch] = (raw, marker)
        batch_hashes[str(batch)] = sha256(raw).hexdigest()
    merged = merge_batches(batches)
    parsed = {}
    hashes = {}
    for year in YEARS:
        raw = (args.bls_dir / f"bls-{year}.html").read_bytes()
        hashes[year] = verify_bls_snapshot(raw, getattr(args, f"sha256_{year}"))
        parsed[year], _ = parse_bls_year(raw, year)
    report = analyze_crossyear(merged, MARKER, parsed,
                               source_hashes=hashes)
    report["mt5_verified_source_batch_sha256"] = batch_hashes
    _write_new(args.merged_csv, merged)
    _write_new(args.output, (json.dumps(report, sort_keys=True, indent=2) + "\n").encode())
    print("MT5_CROSSYEAR_UTC_RESEARCH_ONLY " + json.dumps({
        "anchors": report["anchor_count"],
        "unique_offsets": sorted(set(report["observed_server_minus_utc_seconds_by_day"].values())),
        "backtest_permitted": False,
    }, sort_keys=True), flush=True)


if __name__ == "__main__":
    try:
        main()
    except (Mt5UtcCalibrationError, ValueError, OSError) as exc:
        print("MT5_CROSSYEAR_PROBE_FAILED: " + str(exc), file=sys.stderr, flush=True)
        raise SystemExit(1) from None
