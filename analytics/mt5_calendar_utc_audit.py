"""Source-pinned UTC anchor audit of the FULL MT5 raw calendar (research only).

US BLS publication schedules are independent timing references, *not* the
historical news provider. This module certifies only exactly matched BLS
release instants; it never extrapolates an offset to unrelated MT5 events.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import csv
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path

from analytics.historical_official_bls_probe import parse_bls_year, source_url
from analytics.mt5_calendar_quarterly import RAW_HEADER, QuarterEvidenceError, _clock
from analytics.mt5_calendar_utc_probe import _utc_instant, verify_bls_snapshot


EXPECTED_PREFIX_CODE = (
    ("Employment Situation for ", "nonfarm-payrolls"),
    ("Consumer Price Index for ", "consumer-price-index-mm"),
    ("Producer Price Index for ", "producer-price-index-mm"),
)
END_UTC = datetime(2026, 11, 1, tzinfo=timezone.utc)
START_UTC = datetime(2023, 1, 1, tzinfo=timezone.utc)
RAW_LIMIT = 40_000_000


class UtcEvidenceError(ValueError):
    """Raw provenance or the official clock correlation is not acceptable."""


def _source_rows(raw: bytes, manifest: dict, source_sha: str, *, currency="USD"):
    if currency not in ("USD", "EUR"):
        raise UtcEvidenceError("MT5_UTC_SOURCE_CURRENCY_UNAPPROVED")
    if (not isinstance(raw, bytes) or not 0 < len(raw) <= RAW_LIMIT
        or not isinstance(source_sha, str) or len(source_sha) != 64
        or sha256(raw).hexdigest() != source_sha):
        raise UtcEvidenceError("MT5_UTC_SOURCE_RAW_SHA_MISMATCH")
    if (not isinstance(manifest, dict)
        or manifest.get("schema") != "ALGIN_MT5_FULL_RAW_COLLECTION_V1"
        or manifest.get("combined_raw_sha256") != source_sha
        or manifest.get("quarter_count") != 16
        or manifest.get("month_count") != 46
        or manifest.get("month_currency_window_count") != 92
        or manifest.get("all_expected_raw_query_windows_completed") is not True
        or manifest.get("utc_normalization_verified") is not False
        or manifest.get("backtest_permitted") is not False):
        raise UtcEvidenceError("MT5_UTC_SOURCE_MANIFEST_INVALID")
    try:
        reader = csv.DictReader(raw.decode("utf-8-sig").splitlines(), strict=True)
        if reader.fieldnames != RAW_HEADER:
            raise UtcEvidenceError("MT5_UTC_SOURCE_SCHEMA_INVALID")
        rows = list(reader)
    except (UnicodeError, csv.Error) as exc:
        raise UtcEvidenceError("MT5_UTC_SOURCE_CSV_INVALID") from exc
    if not rows or len(rows) != manifest.get("total_events") or len(rows) > 100_000:
        raise UtcEvidenceError("MT5_UTC_SOURCE_ROW_COUNT_INVALID")
    source_by_day_code = defaultdict(list)
    seen = set()
    for row in rows:
        if None in row or any(x is None for x in row.values()):
            raise UtcEvidenceError("MT5_UTC_SOURCE_ROW_MALFORMED")
        if row["source_currency"] != currency:
            continue
        if (row["schema_version"] != "1"
            or row["time_mode_code"] not in ("0", "1", "2", "3")
            or not row["value_id"].isascii() or not row["value_id"].isdecimal()):
            raise UtcEvidenceError(f"MT5_UTC_{currency}_ROW_INVALID")
        server = _clock(row["server_time"])
        key = (server.date().isoformat(), row["event_code"])
        ident = row["value_id"]
        if ident in seen:
            raise UtcEvidenceError("MT5_UTC_DUPLICATE_SOURCE_IDENTITY")
        seen.add(ident)
        source_by_day_code[key].append(row)
    return source_by_day_code, len(rows)


def audit(raw: bytes, manifest: dict, official: dict[int, list[dict]],
          official_hashes: dict[int, str], *, source_sha: str):
    """Correlate exact event codes and dates against independently timed BLS."""
    by_code, source_count = _source_rows(raw, manifest, source_sha)
    years = set(range(2023, 2027))
    if (set(official) != years or set(official_hashes) != years
        or any(not isinstance(official_hashes[y], str)
               or len(official_hashes[y]) != 64 for y in years)):
        raise UtcEvidenceError("MT5_UTC_BLS_SOURCE_YEARS_INCOMPLETE")
    results = []
    seen_official = set()
    seen_source = set()
    for year in sorted(years):
        if not isinstance(official[year], list):
            raise UtcEvidenceError("MT5_UTC_BLS_EVENTS_INVALID")
        for event in official[year]:
            if (not isinstance(event, dict)
                or event.get("source") != source_url(year)
                or not isinstance(event.get("title"), str)):
                raise UtcEvidenceError("MT5_UTC_BLS_PROVENANCE_INVALID")
            matched = [(prefix, code) for prefix, code in EXPECTED_PREFIX_CODE
                       if event["title"].startswith(prefix)]
            if not matched:
                continue
            when = _utc_instant(event["time_utc"])
            if not START_UTC <= when < END_UTC:
                continue
            _, code = matched[0]
            day = when.date().isoformat()
            identity = (day, code)
            if identity in seen_official:
                raise UtcEvidenceError("MT5_UTC_BLS_SAME_DAY_DUPLICATE")
            seen_official.add(identity)
            candidates = by_code.get(identity, [])
            entry = {
                "day": day, "year": year, "month": when.month,
                "mt5_expected_code": code, "official_bls_title": event["title"],
                "official_utc": when.isoformat().replace("+00:00", "Z"),
                "official_source_sha256": official_hashes[year],
                "source_candidate_count": len(candidates),
                "mt5_value_id": None, "mt5_server_time": None,
                "server_minus_official_utc_seconds": None,
            }
            if code == "consumer-price-index-mm":
                # Related code names are *inventory*, not certified aliases.
                # A single BLS CPI publication day may have multiple MT5
                # server-clock values even for closely related CPI variants.
                related = [
                    {"event_code": row["event_code"],
                     "server_time": row["server_time"],
                     "time_mode_code": row["time_mode_code"],
                     "value_id": row["value_id"]}
                    for (candidate_day, candidate_code), rows in by_code.items()
                    if candidate_day == day and
                    candidate_code.startswith("consumer-price-index")
                    for row in rows
                ]
                related.sort(key=lambda item: (item["server_time"], item["event_code"], item["value_id"]))
                clocks = sorted({item["server_time"] for item in related
                                 if item["time_mode_code"] == "0"})
                entry["related_cpi_source_variants_not_aliases"] = related
                entry["related_cpi_distinct_server_clocks"] = clocks
                entry["related_cpi_server_clocks_diverge"] = len(clocks) > 1
            if len(candidates) == 0:
                entry["status"] = "EXPECTED_MT5_CODE_ABSENT"
            elif len(candidates) > 1:
                entry["status"] = "MT5_CODE_AMBIGUOUS"
            else:
                row = candidates[0]
                entry["mt5_value_id"] = row["value_id"]
                entry["mt5_server_time"] = row["server_time"]
                if row["time_mode_code"] != "0":
                    entry["status"] = "MT5_EVENT_TIME_NOT_EXACT"
                else:
                    if row["value_id"] in seen_source:
                        raise UtcEvidenceError("MT5_UTC_SOURCE_REUSED")
                    seen_source.add(row["value_id"])
                    server = _clock(row["server_time"])
                    offset = int((server - when.replace(tzinfo=None)).total_seconds())
                    if abs(offset) > 14 * 3600 or offset % 3600:
                        entry["status"] = "MT5_ANCHOR_CLOCK_NOT_WHOLE_HOUR"
                    else:
                        entry["status"] = "BLS_EXACT_ANCHOR"
                        entry["server_minus_official_utc_seconds"] = offset
            results.append(entry)
    if not results:
        raise UtcEvidenceError("MT5_UTC_BLS_ANCHOR_INVENTORY_EMPTY")
    results.sort(key=lambda e: (e["day"], e["mt5_expected_code"]))
    month_offsets = defaultdict(list)
    for entry in results:
        if entry["status"] == "BLS_EXACT_ANCHOR":
            month_offsets[entry["day"][:7]].append(entry)
    all_months = [f"{year}-{month:02d}" for year in range(2023, 2027)
                  for month in range(1, 13) if (year, month) <= (2026, 10)]
    per_month = []
    for month in all_months:
        anchors = month_offsets.get(month, [])
        offsets = sorted({a["server_minus_official_utc_seconds"] for a in anchors})
        dates = {a["day"] for a in anchors}
        # A consistent month is still only corroboration from THIS source
        # and these event types: never a general MT5 server UTC rule.
        status = (
            "BLS_ANCHOR_OFFSETS_MIXED" if len(offsets) > 1 else
            "BLS_ANCHOR_SAMPLE_CONSISTENT_NOT_GENERALIZED" if len(dates) >= 2 else
            "BLS_ANCHOR_SAMPLE_INSUFFICIENT"
        )
        per_month.append({
            "month": month, "verified_anchor_count": len(anchors),
            "distinct_anchor_days": len(dates),
            "observed_offsets_seconds": offsets,
            "status": status,
        })
    status_counts = Counter(e["status"] for e in results)
    offset_counts = Counter(e["server_minus_official_utc_seconds"] for e in results
                            if e["status"] == "BLS_EXACT_ANCHOR")
    related_cpi_clock_conflicts = [
        e["day"] for e in results if e.get("related_cpi_server_clocks_diverge")
    ]
    return {
        "schema": "ALGIN_MT5_FULL_BLS_UTC_ANCHOR_AUDIT_V1",
        "research_only": True,
        "mt5_source_raw_sha256": source_sha,
        "mt5_source_row_count": source_count,
        "official_bls_source_sha256_by_year": {
            str(y): official_hashes[y] for y in sorted(years)
        },
        "official_watchlist_release_count_in_scope": len(results),
        "status_counts": dict(sorted(status_counts.items())),
        "observed_offset_seconds_counts": {
            str(k): offset_counts[k] for k in sorted(offset_counts)
        },
        "related_cpi_codes_with_divergent_clock_days": related_cpi_clock_conflicts,
        "month_count": len(per_month),
        "per_month": per_month,
        "anchors": results,
        "blanket_two_hour_correction_approved": False,
        "general_mt5_event_utc_calibration_verified": False,
        "historic_point_in_time_schedule_verified": False,
        "news_filter_backtest_permitted": False,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw", required=True, type=Path)
    parser.add_argument("--manifest", required=True, type=Path)
    parser.add_argument("--source-sha256", required=True)
    parser.add_argument("--bls-dir", required=True, type=Path)
    for year in range(2023, 2027):
        parser.add_argument(f"--bls-sha256-{year}", required=True)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args(argv)
    official = {}
    hashes = {}
    for year in range(2023, 2027):
        data = (args.bls_dir / f"bls-{year}.html").read_bytes()
        hashes[year] = verify_bls_snapshot(data, getattr(args, f"bls_sha256_{year}"))
        official[year], _ = parse_bls_year(data, year)
    report = audit(args.raw.read_bytes(),
                   json.loads(args.manifest.read_text(encoding="utf-8")),
                   official, hashes, source_sha=args.source_sha256)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf-8") as target:
        json.dump(report, target, indent=2, sort_keys=True)
        target.write("\n")
    print("ALGIN_MT5_BLS_UTC_ANCHORS_RESEARCH_ONLY " + json.dumps({
        "source_rows": report["mt5_source_row_count"],
        "release_count": report["official_watchlist_release_count_in_scope"],
        "statuses": report["status_counts"],
        "offset_counts": report["observed_offset_seconds_counts"],
        "backtest_permitted": False,
    }, sort_keys=True), flush=True)


if __name__ == "__main__":
    try:
        main()
    except (UtcEvidenceError, QuarterEvidenceError, ValueError, OSError) as exc:
        message = str(exc) if isinstance(exc, UtcEvidenceError) else "MT5_UTC_EVIDENCE_UNAVAILABLE"
        raise SystemExit("ALGIN_MT5_FULL_UTC_AUDIT_FAILED: " + message) from None
