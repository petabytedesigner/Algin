"""Source-pinned Fed FOMC / MT5 original server-clock correlation.

Research only. The official Federal Reserve statement supplies the timestamp
for its statement, and an associated policy-rate decision, on that day. This
does NOT calibrate any other MT5 calendar family, or permit news backtests.
"""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path

from analytics.historical_official_fomc_probe import (
    YEARS, FedEvidenceError, index_url, parse_statement, statement_links,
)
from analytics.mt5_calendar_quarterly import QuarterEvidenceError, _clock
from analytics.mt5_calendar_utc_audit import (
    END_UTC, START_UTC, UtcEvidenceError, _source_rows,
)
from analytics.mt5_calendar_utc_probe import _utc_instant


REPORT_SCHEMA = "CATEGORY30_OFFICIAL_FOMC_RESEARCH_PILOT_V1"
STATEMENT_CODE = "fomc-meeting-statement"
ASSOCIATED_RATE_CODE = "fed-interest-rate-decision"


def official_from_snapshots(source_dir: Path):
    """Reparse original official HTML; verify all file hashes against manifest."""
    report = json.loads((source_dir / "report.json").read_text(encoding="utf-8"))
    if (report.get("schema") != REPORT_SCHEMA
        or report.get("research_only") is not True
        or report.get("net_pnl_backtest_permitted") is not False
        or report.get("historical_eur_usd_news_completeness_attested") is not False):
        raise UtcEvidenceError("FOMC_OFFICIAL_REPORT_CONTRACT_INVALID")
    years = report.get("annual_sources")
    if not isinstance(years, list) or len(years) != len(YEARS):
        raise UtcEvidenceError("FOMC_OFFICIAL_YEAR_MANIFEST_INVALID")
    releases = []
    proofs = {}
    for expected, year_info in zip(YEARS, years):
        if (not isinstance(year_info, dict)
            or year_info.get("year") != expected
            or year_info.get("index_url") != index_url(expected)):
            raise UtcEvidenceError("FOMC_OFFICIAL_YEAR_INVALID")
        index_name = f"fomc-{expected}-index.html"
        index_data = (source_dir / "snapshots" / index_name).read_bytes()
        index_digest = sha256(index_data).hexdigest()
        if index_digest != year_info.get("index_sha256"):
            raise UtcEvidenceError("FOMC_OFFICIAL_INDEX_SHA_MISMATCH")
        links = statement_links(index_data, expected)
        expected_shas = year_info.get("statement_sha256")
        if (year_info.get("statement_count") != len(links)
            or not isinstance(expected_shas, dict)
            or set(expected_shas) != set(links)):
            raise UtcEvidenceError("FOMC_OFFICIAL_STATEMENT_MANIFEST_INVALID")
        proofs[str(expected)] = {"index_sha256": index_digest, "statement_count": len(links)}
        for link in links:
            page = (source_dir / "snapshots" / link.rsplit("/", 1)[-1]).read_bytes()
            digest = sha256(page).hexdigest()
            if digest != expected_shas[link]:
                raise UtcEvidenceError("FOMC_OFFICIAL_STATEMENT_SHA_MISMATCH")
            release = parse_statement(page, link)
            release["official_source_sha256"] = digest
            releases.append(release)
    if len({r["time_utc"] for r in releases}) != len(releases):
        raise UtcEvidenceError("FOMC_OFFICIAL_DUPLICATE_RELEASE")
    return sorted(releases, key=lambda r: r["time_utc"]), proofs


def audit(raw: bytes, manifest: dict, releases: list[dict], *, source_sha: str,
          official_proofs: dict):
    """Record observations, leaving missing/nonexact/ambiguous times unresolved."""
    by_code, raw_row_count = _source_rows(raw, manifest, source_sha)
    if (not isinstance(releases, list) or not releases
        or not isinstance(official_proofs, dict)
        or set(official_proofs) != {str(y) for y in YEARS}):
        raise UtcEvidenceError("FOMC_RELEASE_PROVENANCE_INVALID")
    seen_release = set()
    observations = []
    for release in releases:
        if (not isinstance(release, dict)
            or release.get("title") != "Federal Reserve issues FOMC statement"
            or release.get("agency") != "FED_FOMC"
            or release.get("currency") != "USD"
            or not isinstance(release.get("official_source_sha256"), str)
            or len(release["official_source_sha256"]) != 64):
            raise UtcEvidenceError("FOMC_RELEASE_IDENTITY_INVALID")
        instant = _utc_instant(release["time_utc"])
        if not START_UTC <= instant < END_UTC:
            continue
        day = instant.date().isoformat()
        if day in seen_release:
            raise UtcEvidenceError("FOMC_RELEASE_DAY_DUPLICATE")
        seen_release.add(day)
        for code in (STATEMENT_CODE, ASSOCIATED_RATE_CODE):
            candidates = by_code.get((day, code), [])
            item = {
                "day": day, "mt5_event_code": code,
                "identity_basis": "OFFICIAL_FOMC_STATEMENT" if code == STATEMENT_CODE
                                  else "POLICY_RATE_DECISION_ASSOCIATED_WITH_SAME_RELEASE",
                "official_utc": release["time_utc"],
                "official_source": release["source"],
                "official_source_sha256": release["official_source_sha256"],
                "source_candidate_count": len(candidates),
                "mt5_value_id": None, "mt5_server_time": None,
                "server_minus_official_utc_seconds": None,
            }
            if len(candidates) == 0:
                item["status"] = "EXPECTED_MT5_CODE_ABSENT"
            elif len(candidates) > 1:
                item["status"] = "MT5_CODE_AMBIGUOUS"
            else:
                row = candidates[0]
                item["mt5_value_id"] = row["value_id"]
                item["mt5_server_time"] = row["server_time"]
                if row["time_mode_code"] != "0":
                    item["status"] = "MT5_EVENT_TIME_NOT_EXACT"
                else:
                    difference = int((_clock(row["server_time"]) -
                                      instant.replace(tzinfo=None)).total_seconds())
                    if abs(difference) > 14*3600 or difference % 3600:
                        item["status"] = "MT5_ANCHOR_CLOCK_NOT_WHOLE_HOUR"
                    else:
                        item["status"] = "FOMC_SOURCE_CORROBORATED_CLOCK"
                        item["server_minus_official_utc_seconds"] = difference
            observations.append(item)
    if not observations:
        raise UtcEvidenceError("FOMC_NO_IN_SCOPE_OFFICIAL_RELEASES")
    observations.sort(key=lambda e: (e["day"], e["mt5_event_code"]))
    counts = Counter(e["status"] for e in observations)
    offsets = Counter(e["server_minus_official_utc_seconds"] for e in observations
                      if e["status"] == "FOMC_SOURCE_CORROBORATED_CLOCK")
    return {
        "schema": "ALGIN_MT5_FOMC_FULL_CLOCK_ANCHORS_V1",
        "research_only": True,
        "mt5_source_raw_sha256": source_sha,
        "mt5_source_row_count": raw_row_count,
        "official_fomc_source_proofs": official_proofs,
        "official_fomc_release_days_in_scope": len(seen_release),
        "event_code_status_counts": dict(sorted(counts.items())),
        "event_code_observed_offset_seconds_counts": {
            str(k): offsets[k] for k in sorted(offsets)
        },
        "event_code_observations": observations,
        "unrelated_mt5_event_utc_verified": False,
        "eur_mt5_event_utc_verified": False,
        "blanket_two_hour_correction_approved": False,
        "historic_point_in_time_schedule_verified": False,
        "news_filter_backtest_permitted": False,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw", required=True, type=Path)
    parser.add_argument("--manifest", required=True, type=Path)
    parser.add_argument("--source-sha256", required=True)
    parser.add_argument("--fomc-dir", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args(argv)
    official, proofs = official_from_snapshots(args.fomc_dir)
    report = audit(args.raw.read_bytes(),
                   json.loads(args.manifest.read_text(encoding="utf-8")),
                   official, source_sha=args.source_sha256,
                   official_proofs=proofs)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf-8") as target:
        json.dump(report, target, indent=2, sort_keys=True)
        target.write("\n")
    print("ALGIN_MT5_FOMC_CLOCK_RESEARCH_ONLY " + json.dumps({
        "official_release_days": report["official_fomc_release_days_in_scope"],
        "statuses": report["event_code_status_counts"],
        "offsets": report["event_code_observed_offset_seconds_counts"],
        "backtest_permitted": False,
    }, sort_keys=True), flush=True)


if __name__ == "__main__":
    try:
        main()
    except (UtcEvidenceError, FedEvidenceError, QuarterEvidenceError,
            ValueError, OSError, KeyError) as exc:
        code = str(exc) if isinstance(exc, UtcEvidenceError) else "FOMC_EVIDENCE_UNAVAILABLE"
        raise SystemExit("ALGIN_MT5_FOMC_CLOCK_AUDIT_FAILED: " + code) from None
