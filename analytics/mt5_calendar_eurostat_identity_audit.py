"""Frozen MT5 EUR inflation event identity inventory (research only).

The MT5 country ID 999 denotes "European Union", not a proven euro-area
statistical series. Even on dates that coincide with official Eurostat HICP
releases, exact product identity and the publication clock stay unresolved.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from datetime import date
from hashlib import sha256
import json
from pathlib import Path

from analytics.mt5_calendar_quarterly import _clock
from analytics.mt5_calendar_utc_audit import UtcEvidenceError, _source_rows


RAW_SHA256 = "a9b48206cad34e049822dcb7ebdb36b390d8332eb1f2a90c8c9defc90968e8e9"
SCHEMA = "ALGIN_MT5_EUR_HICP_IDENTITY_INVENTORY_V1"
MAIN_ID = "999030013"  # MT5 EU-group CPI y/y; NOT proven euro-area HICP
PAIR_ID = "999030011"  # MT5 EU-group CPI m/m; NOT an independent release
COUNTRY_ID = {
    "250": "France", "276": "Germany", "380": "Italy", "724": "Spain",
}
NATIONAL_HICP_ID = {
    "250010004": "France", "276010023": "Germany",
    "380010004": "Italy", "724010004": "Spain",
}
# Official primary Eurostat articles independently located by date and
# publication phase. This is NOT a SHA-attested original-article archive.
OFFICIAL_PILOT = {
    "2023-01-06": {
        "phase": "FLASH", "reference_month": "2022-12",
        "url": "https://ec.europa.eu/eurostat/web/products-euro-indicators/w/2-06012023-ap",
    },
    "2023-01-18": {
        "phase": "FINAL", "reference_month": "2022-12",
        "url": "https://ec.europa.eu/eurostat/web/products-euro-indicators/w/2-18012023-ap",
    },
    "2026-10-02": {
        "phase": "FLASH", "reference_month": "2026-09",
        "url": "https://ec.europa.eu/eurostat/web/products-euro-indicators/w/2-02102026-ap",
    },
    "2026-10-16": {
        "phase": "FINAL", "reference_month": "2026-09",
        "url": "https://ec.europa.eu/eurostat/web/products-euro-indicators/w/2-16102026-ap",
    },
}


def audit(raw: bytes, manifest: dict, *, sha: str = RAW_SHA256):
    """Return fail-closed date/phase candidates, never UTC offsets."""
    if sha != RAW_SHA256:
        raise UtcEvidenceError("EUROSTAT_SOURCE_NOT_FROZEN_ORIGINAL")
    grouped, total = _source_rows(raw, manifest, sha, currency="EUR")
    eu_by_id = defaultdict(list)
    national = defaultdict(list)
    all_eu_cpi_by_day = defaultdict(list)
    for (day, _code), rows in grouped.items():
        for row in rows:
            event_id = row["event_id"]
            if event_id.startswith("999") and "consumer-price-index" in row["event_code"]:
                eu_by_id[event_id].append(row)
                all_eu_cpi_by_day[day].append(row)
            if event_id in NATIONAL_HICP_ID and row["event_code"] == "hicp-yy":
                national[event_id].append(row)
    primary = eu_by_id[MAIN_ID]
    pair = eu_by_id[PAIR_ID]
    if len(primary) != 92 or len(pair) != 92 or not primary:
        raise UtcEvidenceError("EUROSTAT_FROZEN_EU_CPI_COUNTS_MISMATCH")
    if len(national) != 4 or sum(map(len, national.values())) != 369:
        raise UtcEvidenceError("EUROSTAT_FROZEN_NATIONAL_HICP_COUNTS_MISMATCH")

    by_primary_day = defaultdict(list)
    by_pair_day = defaultdict(list)
    by_month = Counter()
    for row in primary:
        if (row["event_code"] != "consumer-price-index-yy"
            or row["source_currency"] != "EUR"
            or row["time_mode_code"] != "0"
            or row["importance_code"] != "3"):
            raise UtcEvidenceError("EUROSTAT_FROZEN_PRIMARY_IDENTITY_MISMATCH")
        clock = _clock(row["server_time"])
        by_primary_day[clock.date().isoformat()].append(row)
        by_month[clock.strftime("%Y-%m")] += 1
    for row in pair:
        if (row["event_code"] != "consumer-price-index-mm"
            or row["source_currency"] != "EUR"
            or row["time_mode_code"] != "0"):
            raise UtcEvidenceError("EUROSTAT_FROZEN_PAIR_IDENTITY_MISMATCH")
        by_pair_day[_clock(row["server_time"]).date().isoformat()].append(row)

    if (len(by_primary_day) != 92
        or any(len(rows) != 1 for rows in by_primary_day.values())
        or set(by_primary_day) != set(by_pair_day)
        or any(len(rows) != 1 for rows in by_pair_day.values())
        or len(by_month) != 46
        or set(by_month.values()) != {1, 2, 3}
        or Counter(by_month.values()) != {1: 8, 2: 30, 3: 8}):
        raise UtcEvidenceError("EUROSTAT_FROZEN_DAY_OR_MONTH_COVERAGE_MISMATCH")

    observations = []
    for day, rows in sorted(by_primary_day.items()):
        row, companion = rows[0], by_pair_day[day][0]
        if row["server_time"] != companion["server_time"]:
            raise UtcEvidenceError("EUROSTAT_FROZEN_CPI_PAIR_CLOCK_DIVERGENCE")
        official = OFFICIAL_PILOT.get(day)
        observations.append({
            "mt5_server_date": day,
            "mt5_server_time_unconverted": row["server_time"],
            "mt5_event_id": MAIN_ID,
            "mt5_value_id": row["value_id"],
            "companion_event_id": PAIR_ID,
            "companion_value_id": companion["value_id"],
            "same_day_eu_cpi_related_variant_count": len(all_eu_cpi_by_day[day]),
            "official_eurostat_reference": official,
            "identity_status": (
                "EUROSTAT_DATE_PHASE_REFERENCE_LOCATED_IDENTITY_UNATTESTED"
                if official else "EU_GROUP_CPI_DATE_UNMATCHED_TO_OFFICIAL_RELEASE"
            ),
            "official_release_utc": None,
            "server_minus_official_utc_seconds": None,
        })

    return {
        "schema": SCHEMA,
        "research_only": True,
        "source_raw_sha256": sha,
        "source_row_count": total,
        "mt5_country_999_definition": "European Union (MT5), NOT proven euro-area HICP",
        "mt5_eu_cpi_primary_count": len(primary),
        "mt5_eu_cpi_companion_count": len(pair),
        "months_in_frozen_window": len(by_month),
        "publication_counts_per_month": dict(sorted(by_month.items())),
        "publication_count_distribution": dict(sorted(Counter(by_month.values()).items())),
        "national_hicp_distinct_from_eu_group": [
            {"mt5_event_id": ident, "country": country, "rows": len(national[ident])}
            for ident, country in sorted(NATIONAL_HICP_ID.items())
        ],
        "official_date_phase_reference_only_count": len(OFFICIAL_PILOT),
        "official_release_pages_sha_attested": False,
        "event_id_999_proven_euro_area_statistical_identity": False,
        "utc_calibration_verified": False,
        "point_in_time_availability_verified": False,
        "historical_news_completeness_verified": False,
        "backtest_news_filter_permitted": False,
        "observations": observations,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw", type=Path, required=True)
    parser.add_argument("--raw-manifest", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = audit(args.raw.read_bytes(), json.loads(args.raw_manifest.read_text()))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({key: value for key, value in result.items()
                      if key not in ("observations", "publication_counts_per_month")},
                     indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
