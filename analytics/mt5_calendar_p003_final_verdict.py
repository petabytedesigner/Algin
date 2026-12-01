"""Category 30 P0-03 final historical news-evidence acceptance decision.

This is a source-pinned, deterministic NO-GO/PASS gate, NOT a price backtest,
UTC converter, historical news provider or source of broker permissions.
Only directly matched original MT5 value IDs get a family-specific proof.
Unmatched events are UNKNOWN, never inferred news-free.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import csv
from hashlib import sha256
import json
from pathlib import Path

from analytics.mt5_calendar_quarterly import RAW_HEADER, _clock
from analytics.mt5_calendar_utc_audit import _source_rows


RAW_SHA = "a9b48206cad34e049822dcb7ebdb36b390d8332eb1f2a90c8c9defc90968e8e9"
SCHEMA = "ALGIN_CATEGORY30_P003_FINAL_NEWS_EVIDENCE_VERDICT_V1"
FAMILIES = {
    "BLS": {
        "file": "mt5-full-bls-clock-report.json",
        "sha": "73b9671123ae46cb2ed537a00d7c7db993c1f038e8ac72b6f6be6d2531a81abe",
        "schema": "ALGIN_MT5_FULL_BLS_UTC_ANCHOR_AUDIT_V1",
        "rows_key": "anchors", "count": 135, "match_count": 134,
        "matched_status": "BLS_EXACT_ANCHOR", "currency": "USD",
        "proof": "EXACT_PRIMARY_SOURCE_RELEASE_ANCHOR",
    },
    "FOMC": {
        "file": "official-fomc-mt5-clock-report.json",
        "sha": "3218313584a069206f3ac7d270ab08adc848df371ab9f519479ecd3517f2f3a9",
        "schema": "ALGIN_MT5_FOMC_FULL_CLOCK_ANCHORS_V1",
        "rows_key": "event_code_observations", "count": 62, "match_count": 62,
        "matched_status": "FOMC_SOURCE_CORROBORATED_CLOCK", "currency": "USD",
        "proof": "OFFICIAL_SOURCE_CORROBORATED_SCHEDULE_CLOCK",
    },
    "ECB": {
        "file": "mt5-ecb-official-frozen-replay.json",
        "sha": "06f0367f143d569d4cdc4d9c0dcc2edc2d9201fb905c7dc9269c134119b99f30",
        "schema": "ALGIN_MT5_ECB_POLICY_SCHEDULE_CLOCK_AUDIT_V1",
        "rows_key": "observations", "count": 93, "match_count": 93,
        "matched_status": "ECB_SCHEDULE_CLOCK_CORROBORATED_NOT_ACTUAL",
        "currency": "EUR", "proof": "OFFICIAL_SCHEDULE_NOT_ACTUAL_RELEASE_TIME",
    },
    "BEA": {
        "file": "mt5-bea-actual-clock-replay.json",
        "sha": "fcfc4ed679aabc7a4e72e74927cb75a4d06c003a974db538b043a2b628820420",
        "schema": "ALGIN_MT5_BEA_FULL_ACTUAL_RELEASE_CLOCK_V1",
        "rows_key": "observations", "count": 90, "match_count": 86,
        "matched_status": "BEA_ACTUAL_PUBLICATION_CLOCK_MATCH", "currency": "USD",
        "proof": "ACTUAL_PRIMARY_SOURCE_RELEASE_CLOCK",
    },
    "EUROSTAT": {
        "file": "mt5-eurostat-hicp-full-audit.json",
        "sha": "6ce2e226fa9cc93e4c5ddb7706d012ac112a5d45e8657eef5d9f9f1a44e4df65",
        "schema": "ALGIN_MT5_EUROSTAT_HICP_FULL_PHASE_CLOCK_V1",
        "rows_key": "observations", "count": 92, "match_count": 92,
        "matched_status": None, "currency": "EUR",
        "proof": "OFFICIAL_SCHEDULE_NOT_ACTUAL_RELEASE_TIME",
    },
}


class FinalEvidenceError(ValueError):
    """Pinned historical MT5 source, attribution or acceptance is invalid."""


def _read_bytes(path: Path, max_size: int):
    if (path.is_symlink() or not path.is_file()
        or not 0 < path.stat().st_size <= max_size):
        raise FinalEvidenceError("P003_EVIDENCE_FILE_MISSING_OR_UNSAFE")
    return path.read_bytes()


def _original_rows(raw: bytes, manifest: dict):
    if sha256(raw).hexdigest() != RAW_SHA:
        raise FinalEvidenceError("P003_FROZEN_MT5_RAW_SHA_MISMATCH")
    for currency in ("USD", "EUR"):
        _source_rows(raw, manifest, RAW_SHA, currency=currency)
    try:
        parsed = csv.DictReader(raw.decode("utf-8-sig").splitlines(), strict=True)
        if parsed.fieldnames != RAW_HEADER:
            raise FinalEvidenceError("P003_FROZEN_MT5_CSV_HEADER_INVALID")
        rows = list(parsed)
    except (ValueError, csv.Error, UnicodeError) as exc:
        raise FinalEvidenceError("P003_FROZEN_MT5_CSV_INVALID") from exc
    if len(rows) != 26518:
        raise FinalEvidenceError("P003_FROZEN_MT5_COUNT_INVALID")
    by_id = {}
    for row in rows:
        ident = row.get("value_id")
        if (not ident or ident in by_id
            or row["source_currency"] not in ("USD", "EUR")
            or row["time_mode_code"] not in ("0", "1", "2", "3")
            or row["importance_code"] not in ("0", "1", "2", "3")
            or not row["event_id"].isdecimal()
            or row["schema_version"] != "1"):
            raise FinalEvidenceError("P003_FROZEN_MT5_ROW_IDENTITY_INVALID")
        _clock(row["server_time"])
        by_id[ident] = row
    return by_id


def _source_report(report_dir: Path, family: str):
    contract = FAMILIES[family]
    raw = _read_bytes(report_dir / contract["file"], 3_000_000)
    if sha256(raw).hexdigest() != contract["sha"]:
        raise FinalEvidenceError(f"P003_{family}_REPORT_SHA_MISMATCH")
    try:
        report = json.loads(raw)
    except (UnicodeError, ValueError) as exc:
        raise FinalEvidenceError(f"P003_{family}_REPORT_JSON_INVALID") from exc
    rows = report.get(contract["rows_key"])
    if (report.get("schema") != contract["schema"]
        or report.get("research_only") is not True
        or not isinstance(rows, list) or len(rows) != contract["count"]):
        raise FinalEvidenceError(f"P003_{family}_REPORT_CONTRACT_INVALID")
    if family == "BLS":
        ok = (report.get("mt5_source_raw_sha256") == RAW_SHA
              and report.get("status_counts") == {
                  "BLS_EXACT_ANCHOR": 134, "EXPECTED_MT5_CODE_ABSENT": 1})
    elif family == "FOMC":
        ok = (report.get("mt5_source_raw_sha256") == RAW_SHA
              and report.get("event_code_status_counts") == {
                  "FOMC_SOURCE_CORROBORATED_CLOCK": 62})
    elif family == "ECB":
        ok = (report.get("mt5_raw_sha256") == RAW_SHA
              and report.get("status_counts") == {
                  "ECB_SCHEDULE_CLOCK_CORROBORATED_NOT_ACTUAL": 93})
    elif family == "BEA":
        ok = (report.get("original_mt5_raw_sha256") == RAW_SHA
              and report.get("status_counts") == {
                  "BEA_ACTUAL_PUBLICATION_CLOCK_MATCH": 86,
                  "BEA_MT5_PRIMARY_CODE_ABSENT": 3,
                  "BEA_OFFICIAL_RELEASE_CLOCK_UNVERIFIED": 1})
    else:
        ok = (report.get("source_mt5_raw_sha256") == RAW_SHA
              and report.get("flash_count") == 46
              and report.get("final_count") == 46
              and report.get("mt5_minus_official_scheduled_utc_seconds_counts") == {
                  "7200": 92})
    if not ok:
        raise FinalEvidenceError(f"P003_{family}_SOURCE_STATUS_CONTRADICTED")
    # A finished audit cannot be silently promoted into executable news.
    gate_key = ("backtest_news_filter_permitted" if family == "EUROSTAT"
                else "news_filter_backtest_permitted")
    if report.get(gate_key) is not False:
        raise FinalEvidenceError(f"P003_{family}_NEWS_GATE_PROMOTED")
    return rows


def _matched_proofs(rows_by_id: dict, reports: dict):
    proven = {}
    outcomes = {}
    for family, contract in FAMILIES.items():
        rows = reports[family]
        matches = 0
        for source in rows:
            status = contract["matched_status"]
            if status is not None and source.get("status") != status:
                continue
            value_id = source.get("mt5_value_id")
            if not isinstance(value_id, str) or value_id not in rows_by_id:
                raise FinalEvidenceError(f"P003_{family}_VALUE_ID_NOT_IN_ORIGINAL")
            if value_id in proven:
                raise FinalEvidenceError("P003_SAME_MT5_VALUE_ASSIGNED_TO_TWO_SOURCES")
            original = rows_by_id[value_id]
            clock = source.get("mt5_original_server_time" if family == "EUROSTAT"
                               else "mt5_server_time")
            code = ("consumer-price-index-yy" if family == "EUROSTAT"
                    else source.get("mt5_expected_code" if family == "BLS"
                                    else "mt5_event_code"))
            expected_day = source.get("day")
            if (original["source_currency"] != contract["currency"]
                or original["server_time"] != clock
                or original["event_code"] != code
                or original["time_mode_code"] != "0"
                or (expected_day and _clock(clock).date().isoformat() != expected_day)
                or (family == "EUROSTAT" and original["event_id"] != "999030013")):
                raise FinalEvidenceError(f"P003_{family}_RAW_EVENT_IDENTITY_MISMATCH")
            proven[value_id] = family
            matches += 1
        if matches != contract["match_count"]:
            raise FinalEvidenceError(f"P003_{family}_MATCHED_COUNT_INVALID")
        outcomes[family] = {
            "official_records": contract["count"],
            "original_mt5_value_ids_matched": matches,
            "evidence_type": contract["proof"],
            "report_sha256": contract["sha"],
            "actual_release_instant_certified_for_all": False,
            "authorizes_unlisted_event_codes": False,
        }
    if len(proven) != 467:
        raise FinalEvidenceError("P003_CROSS_FAMILY_UNIQUE_COUNT_INVALID")
    return proven, outcomes


def _summarize(rows_by_id: dict, proven: dict):
    if not set(proven) <= set(rows_by_id):
        raise FinalEvidenceError("P003_PROOF_REFERENCES_UNKNOWN_EVENT")
    totals, covered, unknown = Counter(), Counter(), Counter()
    nonexact, unknown_by_code, unresolved = Counter(), defaultdict(Counter), []
    for ident, row in rows_by_id.items():
        currency, importance = row["source_currency"], row["importance_code"]
        if row["time_mode_code"] != "0":
            nonexact["ALL"] += 1
            nonexact[currency] += 1
        if importance != "3":
            continue
        totals[currency] += 1
        if row["time_mode_code"] != "0":
            nonexact["HIGH"] += 1
        if ident in proven:
            covered[currency] += 1
        else:
            unknown[currency] += 1
            unknown_by_code[currency][row["event_code"]] += 1
            unresolved.append({
                "value_id": ident, "source_currency": currency,
                "event_id": row["event_id"], "event_code": row["event_code"],
                "mt5_server_time_unconverted": row["server_time"],
                "time_mode_code": row["time_mode_code"],
                "reason": "NO_MATCHED_INDEPENDENT_OFFICIAL_RELEASE_EVIDENCE",
            })
    if (dict(totals) != {"USD": 1935, "EUR": 555}
        or dict(covered) != {"USD": 207, "EUR": 154}
        or dict(unknown) != {"USD": 1728, "EUR": 401}
        or nonexact["ALL"] != 2129 or nonexact["HIGH"] != 27):
        raise FinalEvidenceError("P003_EXPECTED_FROZEN_COVERAGE_CHANGED")
    unresolved.sort(key=lambda x: (x["mt5_server_time_unconverted"], x["source_currency"],
                                    x["event_code"], int(x["value_id"])))
    return {
        "raw_events_total": len(rows_by_id),
        "high_impact_events_total": sum(totals.values()),
        "high_impact_source_matched": sum(covered.values()),
        "high_impact_not_officially_matched": sum(unknown.values()),
        "all_impact_nonexact_time_mode_count": nonexact["ALL"],
        "high_impact_nonexact_time_mode_count": nonexact["HIGH"],
        "per_currency": {
            cur: {"high_impact_original": totals[cur],
                  "official_source_matched": covered[cur],
                  "not_officially_matched": unknown[cur],
                  "nonexact_time_mode_all_impacts": nonexact[cur],
                  "unmatched_high_impact_by_code": dict(sorted(unknown_by_code[cur].items()))}
            for cur in ("USD", "EUR")
        },
        "unmatched_high_impact_original_event_ids": unresolved,
    }


def audit(raw: bytes, raw_manifest: dict, report_dir: Path):
    by_id = _original_rows(raw, raw_manifest)
    report_rows = {family: _source_report(report_dir, family) for family in FAMILIES}
    proven, family_outcomes = _matched_proofs(by_id, report_rows)
    counts = _summarize(by_id, proven)
    return {
        "schema": SCHEMA,
        "source_original_raw_sha256": RAW_SHA,
        "research_only": True,
        "verification_assessment_complete": True,
        "p003_acceptance_pass": False,
        "p003_verdict": "NO_GO_INCOMPLETE_HISTORICAL_NEWS_EVIDENCE",
        "can_claim_complete_eur_usd_high_impact_coverage": False,
        "point_in_time_advance_calendar_availability_attested": False,
        "actual_publication_instant_attested_for_all_releases": False,
        "blanket_mt5_server_minus_two_hours_approved": False,
        "missing_mt5_source_event_is_a_news_free_day": False,
        "historical_news_filter_backtest_permitted": False,
        "historical_real_net_pnl_backtest_permitted": False,
        "oanda_live_or_practice_orders_activated": False,
        "source_family_evidence": family_outcomes,
        "coverage": counts,
        "blocking_reasons": [
            "2129_HIGH_IMPACT_USD_EUR_EVENTS_LACK_EVENT_SPECIFIC_OFFICIAL_SOURCE_MATCH",
            "27_HIGH_IMPACT_EUR_EVENTS_HAVE_NO_EXACT_TIME_MODE",
            "2129_ALL_IMPACT_EVENTS_HAVE_NONEXACT_MT5_TIME_MODE",
            "HISTORICAL_AS_KNOWN_THEN_SCHEDULE_NOT_ATTESTED_BY_MT5_API",
            "SOURCE_FAMILY_CLOCK_VARIANTS_PREVENT_GLOBAL_MINUS_TWO_HOURS",
            "ECB_EUROSTAT_OFFICIAL_SCHEDULE_NOT_ATTESTED_AS_ACTUAL_PUBLICATION_INSTANT",
            "MT5_COUNTRY_999_NOT_PROVEN_IDENTICAL_TO_EURO_AREA_HICP_SERIES",
            "OTHER_CATEGORY30_REAL_EXECUTION_EVIDENCE_REQUIREMENTS_UNCHANGED",
        ],
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--raw", type=Path, required=True)
    p.add_argument("--raw-manifest", type=Path, required=True)
    p.add_argument("--reports-dir", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    args = p.parse_args()
    report = audit(_read_bytes(args.raw, 40_000_000),
                   json.loads(_read_bytes(args.raw_manifest, 3_000_000)),
                   args.reports_dir)
    if args.output.exists() or args.output.is_symlink():
        raise FinalEvidenceError("P003_REPORT_OVERWRITE_FORBIDDEN")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_bytes((json.dumps(report, sort_keys=True, indent=2) + "\n").encode())
    print(json.dumps({k: v for k, v in report.items()
                      if k not in ("coverage", "source_family_evidence")},
                     sort_keys=True, indent=2)[:3300])
    print("P003_HIGH_IMPACT_COVERAGE " + json.dumps({
        k: v for k, v in report["coverage"].items()
        if k not in ("per_currency", "unmatched_high_impact_original_event_ids")},
        sort_keys=True))


if __name__ == "__main__":
    main()
