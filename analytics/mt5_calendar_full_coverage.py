"""Assemble all 16 independently attested MT5 quarterly RAW source slices.

This asserts complete *query-window* retrieval for Jan 2023--Oct 2026,
not that every economic release or historic UTC instant is verified.
"""
from __future__ import annotations

import argparse
import csv
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path

from analytics.mt5_calendar_quarterly import (
    QuarterEvidenceError, RAW_HEADER, analyze,
)


QUARTERS = tuple((year, quarter) for year in range(2023, 2027)
                 for quarter in range(1, 5))


def combine(shards: dict):
    """Return a manifest and canonical, unconverted source CSV bytes."""
    if not isinstance(shards, dict) or set(shards) != set(QUARTERS):
        raise QuarterEvidenceError("MT5_FULL_QUARTER_COVERAGE_INCOMPLETE")
    combined = StringIO(newline="")
    writer = csv.DictWriter(combined, fieldnames=RAW_HEADER, lineterminator="\r\n")
    writer.writeheader()
    seen_values = set()
    monthly_coverage = set()
    sources = []
    total_events = 0
    currency_totals = {"USD": 0, "EUR": 0}
    untimed_total = 0

    for year, quarter in QUARTERS:
        bundle = shards[(year, quarter)]
        if not isinstance(bundle, tuple) or len(bundle) != 4:
            raise QuarterEvidenceError("MT5_FULL_QUARTER_INPUT_INVALID")
        raw, windows, marker, claimed_report = bundle
        report = analyze(raw, windows, marker, year=year, quarter=quarter)
        if not isinstance(claimed_report, dict) or report != claimed_report:
            raise QuarterEvidenceError("MT5_FULL_SOURCE_REPORT_MISMATCH")
        sources.append({
            "year": year, "quarter": quarter,
            "raw_sha256": report["raw_sha256"],
            "windows_sha256": report["windows_sha256"],
            "marker_sha256": report["marker_sha256"],
            "total_events": report["total_events"],
        })
        untimed_total += report["untimed_event_count"]
        for entry in report["monthly_currency_counts"]:
            key = (year, entry["month"], entry["currency"])
            if key in monthly_coverage:
                raise QuarterEvidenceError("MT5_FULL_DUPLICATE_MONTH_CURRENCY")
            monthly_coverage.add(key)
            currency_totals[entry["currency"]] += entry["count"]

        reader = csv.DictReader(raw.decode("utf-8-sig").splitlines(), strict=True)
        if reader.fieldnames != RAW_HEADER:
            raise QuarterEvidenceError("MT5_FULL_SOURCE_SCHEMA_INVALID")
        for entry in reader:
            identity = (entry["source_currency"], entry["value_id"])
            if identity in seen_values:
                raise QuarterEvidenceError("MT5_FULL_DUPLICATE_EVENT_VALUE")
            seen_values.add(identity)
            writer.writerow(entry)
            total_events += 1
    if (len(monthly_coverage) != 92 or total_events != sum(currency_totals.values())
        or not 0 < total_events <= 100_000):
        raise QuarterEvidenceError("MT5_FULL_WINDOW_OR_EVENT_TOTAL_INVALID")
    output = combined.getvalue().encode("utf-8")
    if len(output) > 40_000_000:
        raise QuarterEvidenceError("MT5_FULL_CANONICAL_SIZE_INVALID")
    manifest = {
        "schema": "ALGIN_MT5_FULL_RAW_COLLECTION_V1",
        "research_only": True,
        "source": "MT5_NATIVE_ECONOMIC_CALENDAR_METAQUOTES_DEMO",
        "price_source": "OANDA_UNCHANGED",
        "server_time_window_start": "2023.01.01 00:00:00",
        "server_time_window_end_exclusive": "2026.11.01 00:00:00",
        "month_count": 46,
        "month_currency_window_count": 92,
        "quarter_count": len(QUARTERS),
        "total_events": total_events,
        "currency_totals": currency_totals,
        "untimed_event_count": untimed_total,
        "sources": sources,
        "combined_raw_sha256": sha256(output).hexdigest(),
        "all_expected_raw_query_windows_completed": True,
        "utc_normalization_verified": False,
        "historic_as_known_then_verified": False,
        "semantic_news_completeness_verified": False,
        "backtest_permitted": False,
    }
    return manifest, output


def load_artifacts(root: Path, *, run_id: str):
    if not isinstance(run_id, str) or not run_id.isascii() or not run_id.isdecimal():
        raise QuarterEvidenceError("MT5_FULL_RUN_ID_INVALID")
    if not root.is_dir() or root.is_symlink():
        raise QuarterEvidenceError("MT5_FULL_ARTIFACT_ROOT_INVALID")
    expected = {
        f"category30-mt5-quarter-{year}-q{quarter}-{run_id}": (year, quarter)
        for year, quarter in QUARTERS
    }
    present = {p.name for p in root.iterdir()}
    if present != set(expected):
        raise QuarterEvidenceError("MT5_FULL_ARTIFACT_SET_INCOMPLETE")
    result = {}
    for directory, key in expected.items():
        item = root / directory
        if not item.is_dir() or item.is_symlink():
            raise QuarterEvidenceError("MT5_FULL_SHARD_DIRECTORY_INVALID")
        filenames = ("algin_mt5_quarter_raw.csv", "algin_mt5_quarter_windows.csv",
                     "algin_mt5_quarter.complete", "quarterly-report.json")
        for filename in filenames:
            file = item / filename
            if not file.is_file() or file.is_symlink():
                raise QuarterEvidenceError("MT5_FULL_SHARD_FILE_MISSING")
        raw, windows, marker = [
            (item / filename).read_bytes() for filename in filenames[:3]
        ]
        try:
            report = json.loads((item / filenames[3]).read_text(encoding="utf-8"))
        except (ValueError, UnicodeError) as exc:
            raise QuarterEvidenceError("MT5_FULL_SHARD_REPORT_INVALID") from exc
        result[key] = (raw, windows, marker, report)
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--artifacts-root", required=True, type=Path)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--output-dir", required=True, type=Path)
    args = parser.parse_args(argv)
    manifest, csv_bytes = combine(load_artifacts(args.artifacts_root,
                                                 run_id=args.run_id))
    args.output_dir.mkdir(parents=True, exist_ok=True)
    with (args.output_dir / "mt5_2023_2026_raw_server_clock.csv").open("xb") as out:
        out.write(csv_bytes)
    with (args.output_dir / "mt5_2023_2026_raw_manifest.json").open(
        "x", encoding="utf-8"
    ) as out:
        json.dump(manifest, out, indent=2, sort_keys=True)
        out.write("\n")
    print("ALGIN_MT5_FULL_RAW_COLLECTION_COMPLETE_RESEARCH_ONLY " + json.dumps({
        "quarter_count": manifest["quarter_count"],
        "month_count": manifest["month_count"],
        "event_count": manifest["total_events"],
        "raw_sha256": manifest["combined_raw_sha256"],
        "utc_verified": False, "backtest_permitted": False,
    }, sort_keys=True), flush=True)


if __name__ == "__main__":
    try:
        main()
    except (QuarterEvidenceError, OSError) as exc:
        message = str(exc) if isinstance(exc, QuarterEvidenceError) else "MT5_FULL_SOURCE_UNAVAILABLE"
        raise SystemExit("ALGIN_MT5_FULL_COLLECTION_FAILED: " + message) from None
