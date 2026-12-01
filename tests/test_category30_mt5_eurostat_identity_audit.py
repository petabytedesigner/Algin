"""MT5 EUR inflation geography/phase guardrails, no fabricated UTC hours."""
import csv
from datetime import date
from hashlib import sha256
from io import StringIO
from unittest import TestCase
from unittest.mock import patch

from analytics.mt5_calendar_quarterly import RAW_HEADER
from analytics import mt5_calendar_eurostat_identity_audit as inventory


def _row(day, event_id, code, ident, *, mode="0", hour="11:00:00",
         importance="3"):
    year, month, _ = (int(v) for v in day.split("-"))
    return {
        "schema_version": "1", "year": str(year), "quarter": str((month - 1) // 3 + 1),
        "month": str(month), "source_currency": "EUR", "value_id": str(ident),
        "event_id": event_id, "server_time": day.replace("-", ".") + " " + hour,
        "importance_code": importance, "time_mode_code": mode,
        "event_code": code, "event_name": "Research identity test",
    }


def _fixture():
    rows = []
    ident = 10000
    for i in range(46):
        year, month = 2023 + i // 12, i % 12 + 1
        n = 1 if 2 <= i <= 9 else 3 if 15 <= i <= 22 else 2
        days = ([15] if n == 1 else [1, 15, 28] if n == 3 else [2, 16])
        if i == 0:
            days = [6, 18]
        elif i == 45:
            days = [2, 16]
        for day in days:
            dt = date(year, month, day).isoformat()
            rows.append(_row(dt, inventory.MAIN_ID, "consumer-price-index-yy", ident))
            ident += 1
            rows.append(_row(dt, inventory.PAIR_ID, "consumer-price-index-mm",
                             ident, importance="2"))
            ident += 1
    for event_id, count in (("250010004", 93), ("276010023", 93),
                            ("380010004", 93), ("724010004", 90)):
        for j in range(count):
            rows.append(_row(f"2024-01-{j % 27 + 1:02d}", event_id,
                             "hicp-yy", ident, importance="1"))
            ident += 1
    return rows


def _encoded(rows):
    stream = StringIO(newline="")
    writer = csv.DictWriter(stream, RAW_HEADER, lineterminator="\r\n")
    writer.writeheader()
    writer.writerows(rows)
    raw = stream.getvalue().encode()
    digest = sha256(raw).hexdigest()
    manifest = {
        "schema": "ALGIN_MT5_FULL_RAW_COLLECTION_V1",
        "quarter_count": 16, "month_count": 46, "month_currency_window_count": 92,
        "all_expected_raw_query_windows_completed": True,
        "utc_normalization_verified": False, "backtest_permitted": False,
        "combined_raw_sha256": digest, "total_events": len(rows),
    }
    return raw, manifest, digest


def _run(rows):
    raw, manifest, digest = _encoded(rows)
    with patch.object(inventory, "RAW_SHA256", digest):
        return inventory.audit(raw, manifest, sha=digest)


class EurostatIdentityInventoryTests(TestCase):
    def test_frozen_46_month_distribution_does_not_assume_two_per_month(self):
        report = _run(_fixture())
        self.assertEqual(report["mt5_eu_cpi_primary_count"], 92)
        self.assertEqual(report["publication_count_distribution"], {1: 8, 2: 30, 3: 8})
        self.assertEqual(report["months_in_frozen_window"], 46)
        self.assertEqual(report["official_date_phase_reference_only_count"], 4)

    def test_pilot_official_releases_are_date_phase_only(self):
        report = _run(_fixture())
        items = {x["mt5_server_date"]: x for x in report["observations"]}
        self.assertEqual(items["2023-01-06"]["official_eurostat_reference"]["phase"],
                         "FLASH")
        self.assertEqual(items["2023-01-18"]["official_eurostat_reference"]["phase"],
                         "FINAL")
        self.assertEqual(items["2026-10-02"]["official_eurostat_reference"]["phase"],
                         "FLASH")
        self.assertEqual(items["2026-10-16"]["official_eurostat_reference"]["phase"],
                         "FINAL")
        self.assertTrue(all(x["official_release_utc"] is None
                            and x["server_minus_official_utc_seconds"] is None
                            for x in report["observations"]))

    def test_mt5_country_id_is_not_auto_promoted_to_euro_area_hicp(self):
        report = _run(_fixture())
        self.assertFalse(report["event_id_999_proven_euro_area_statistical_identity"])
        self.assertFalse(report["utc_calibration_verified"])
        self.assertFalse(report["point_in_time_availability_verified"])
        self.assertFalse(report["backtest_news_filter_permitted"])
        self.assertEqual(sum(x["rows"] for x in report["national_hicp_distinct_from_eu_group"]),
                         369)

    def test_wrong_time_mode_fails_closed(self):
        rows = _fixture()
        rows[0]["time_mode_code"] = "3"
        with self.assertRaisesRegex(ValueError, "PRIMARY_IDENTITY_MISMATCH"):
            _run(rows)

    def test_companion_missing_fails_closed(self):
        rows = _fixture()
        rows.pop(1)
        with self.assertRaisesRegex(ValueError, "CPI_COUNTS_MISMATCH"):
            _run(rows)

    def test_companion_clock_divergence_fails_closed(self):
        rows = _fixture()
        rows[1]["server_time"] = "2023.01.06 12:00:00"
        with self.assertRaisesRegex(ValueError, "PAIR_CLOCK_DIVERGENCE"):
            _run(rows)

    def test_national_series_cannot_be_silently_omitted(self):
        rows = _fixture()
        rows.pop(-1)
        with self.assertRaisesRegex(ValueError, "NATIONAL_HICP_COUNTS_MISMATCH"):
            _run(rows)

    def test_original_provenance_cannot_be_replaced_with_another_hash(self):
        raw, manifest, digest = _encoded(_fixture())
        with self.assertRaisesRegex(ValueError, "SOURCE_NOT_FROZEN_ORIGINAL"):
            inventory.audit(raw, manifest, sha="0" * 64)
        with patch.object(inventory, "RAW_SHA256", digest):
            with self.assertRaisesRegex(ValueError, "SOURCE_RAW_SHA_MISMATCH"):
                inventory.audit(raw + b"tampered", manifest, sha=digest)
