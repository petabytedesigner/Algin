"""BEA primary-source and MT5 USD exact-release fail-closed behaviors."""
import csv
from hashlib import sha256
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from analytics.mt5_calendar_bea_full_audit import (
    BeaEvidenceError, audit, official_from_snapshots,
)
from analytics.mt5_calendar_quarterly import RAW_HEADER


def row(day, code, ident, *, server="14:30:00", mode="0"):
    year, month, _ = (int(x) for x in day.split("-"))
    return dict(schema_version="1", year=str(year), quarter=str((month-1)//3+1),
                month=str(month), source_currency="USD", value_id=str(ident),
                event_id="840010007", server_time=day.replace("-", ".") + " " + server,
                importance_code="3", time_mode_code=mode,
                event_code=code, event_name="BEA test event")


def _raw(rows):
    out = StringIO(newline="")
    writer = csv.DictWriter(out, RAW_HEADER, lineterminator="\r\n")
    writer.writeheader()
    writer.writerows(rows)
    data = out.getvalue().encode()
    digest = sha256(data).hexdigest()
    return data, dict(schema="ALGIN_MT5_FULL_RAW_COLLECTION_V1",
                      quarter_count=16, month_count=46, month_currency_window_count=92,
                      all_expected_raw_query_windows_completed=True,
                      utc_normalization_verified=False, backtest_permitted=False,
                      combined_raw_sha256=digest, total_events=len(rows)), digest


def release(day, product, *, utc="12:30:00"):
    url = f"https://www.bea.gov/news/{day[:4]}/{product.lower()}-{day}"
    return url, dict(source=url, product=product, published_date=day,
                     official_title=f"{product} original BEA release", 
                     official_utc=day+"T"+utc+"Z", raw_sha256="a"*64)


def run(rows, items=None):
    raw, manifest, digest = _raw(rows)
    if items is None:
        items = [release("2026-04-30", "GDP"), release("2026-04-30", "PCE")]
    releases = dict(items)
    return audit(raw, manifest, dict(schema="ALGIN_OFFICIAL_BEA_GDP_PCE_FULL_SNAPSHOTS_V1",
                                     release_counts_by_product={"GDP": 1, "PCE": 1},
                                     releases=releases), raw_sha=digest)


class BeaFullClockAuditTests(unittest.TestCase):
    def test_gdp_and_pce_same_day_are_not_merged_into_one_event(self):
        report = run([
            row("2026-04-30", "gross-domestic-product-qq", 1),
            row("2026-04-30", "pce-price-index-mm", 2),
        ])
        self.assertEqual(report["official_release_count"], 2)
        self.assertEqual(report["observed_offset_seconds_counts"], {"7200": 2})
        self.assertEqual(report["status_counts"], {"BEA_ACTUAL_PUBLICATION_CLOCK_MATCH": 2})
        self.assertFalse(report["news_filter_backtest_permitted"])
        self.assertFalse(report["blanket_two_hour_correction_approved"])

    def test_missing_source_code_is_never_news_free_day(self):
        report = run([row("2026-04-30", "gross-domestic-product-qq", 1)])
        self.assertEqual(report["status_counts"], {
            "BEA_ACTUAL_PUBLICATION_CLOCK_MATCH": 1, "BEA_MT5_PRIMARY_CODE_ABSENT": 1,
        })
        self.assertTrue(report["missing_mt5_primary_code_not_safe_news_free_day"])

    def test_nonexact_duplicate_and_wrong_minute_fail_closed(self):
        report = run([
            row("2026-04-30", "gross-domestic-product-qq", 1, mode="3"),
            row("2026-04-30", "pce-price-index-mm", 2),
            row("2026-04-30", "pce-price-index-mm", 3),
        ])
        self.assertEqual(report["status_counts"], {
            "BEA_MT5_PRIMARY_CODE_AMBIGUOUS": 1, "BEA_MT5_TIME_MODE_NOT_EXACT": 1,
        })
        bad = run([row("2026-04-30", "gross-domestic-product-qq", 1,
                       server="14:31:00")])
        self.assertEqual(bad["status_counts"]["BEA_MT5_CLOCK_NOT_WHOLE_HOUR"], 1)

    def test_same_product_two_official_releases_one_day_rejected(self):
        same_day = [release("2026-04-30", "GDP"),
                    ("https://www.bea.gov/news/2026/another-gdp", dict(
                        release("2026-04-30", "GDP")[1],
                        source="https://www.bea.gov/news/2026/another-gdp"))]
        with self.assertRaisesRegex(BeaEvidenceError, "MULTIPLE_SAME_PRODUCT_DAY"):
            run([row("2026-04-30", "gross-domestic-product-qq", 1)], same_day)

    def test_raw_sha_mismatch_rejected(self):
        data, manifest, _ = _raw([row("2026-04-30", "gross-domestic-product-qq", 1)])
        with self.assertRaisesRegex(ValueError, "RAW_SHA_MISMATCH"):
            audit(data, manifest, dict(schema="ALGIN_OFFICIAL_BEA_GDP_PCE_FULL_SNAPSHOTS_V1",
                                       releases=dict([release("2026-04-30", "GDP")])),
                  raw_sha="0"*64)


if __name__ == "__main__":
    unittest.main()
