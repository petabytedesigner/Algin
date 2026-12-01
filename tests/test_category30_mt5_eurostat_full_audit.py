"""Eurostat HICP original HTML, flash/final phase and clock safety checks."""
import json
from datetime import date
from hashlib import sha256
from pathlib import Path
import re
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from analytics import mt5_calendar_eurostat_full_audit as e
from analytics.mt5_calendar_eurostat_identity_audit import RAW_SHA256, SCHEMA


def _article(day, phase, reference):
    key = date.fromisoformat(day).strftime("%d%m%Y")
    label = date.fromisoformat(day).strftime("%-d %B %Y")
    name = date.fromisoformat(reference + "-01").strftime("%B %Y")
    intro = (
        f"Euro area annual inflation is expected to be 2.5% in {name} "
        "according to a flash estimate from Eurostat."
        if phase == "FLASH" else
        f"The euro area annual inflation rate was 2.5% in {name}. "
        "A flash estimate of euro area inflation was issued previously."
    )
    return (f"<html><head><title>Annual inflation in the euro area - Euro indicators "
            f"- Eurostat</title><meta content='2-{key}-AP'></head>"
            f"<body><h1>Euro indicators {label}</h1><p>Overview {intro}</p>"
            f"<span>Product code: 2-{key}-AP</span></body></html>").encode()


def _fixture():
    report = {"schema": SCHEMA, "research_only": True,
              "source_raw_sha256": RAW_SHA256, "backtest_news_filter_permitted": False,
              "utc_calibration_verified": False, "mt5_eu_cpi_primary_count": 92,
              "observations": []}
    source = {}
    for i in range(46):
        year, month = 2023 + i // 12, i % 12 + 1
        previous_year, previous_month = (year, month - 1) if month > 1 else (year - 1, 12)
        reference = f"{previous_year}-{previous_month:02d}"
        for day_of_month, phase in ((5, "FLASH"), (17, "FINAL")):
            day = f"{year}-{month:02d}-{day_of_month:02d}"
            report["observations"].append({
                "mt5_server_date": day, "mt5_event_id": "999030013",
                "companion_event_id": "999030011", "mt5_value_id": str(1000 + len(source)),
                "mt5_server_time_unconverted": day.replace("-", ".") + " 12:00:00",
                "official_release_utc": None, "server_minus_official_utc_seconds": None,
            })
            source[day] = _article(day, phase, reference)
    return report, source


class EurostatFullAuditTests(unittest.TestCase):
    def test_pilot_html_flash_and_final_ref_months(self):
        for day, phase, month in (("2023-01-06", "FLASH", "2022-12"),
                                  ("2023-01-18", "FINAL", "2022-12"),
                                  ("2026-10-02", "FLASH", "2026-09"),
                                  ("2026-10-16", "FINAL", "2026-09")):
            parsed = e.parse_article(_article(day, phase, month), day)
            self.assertEqual((parsed["phase"], parsed["reference_month"]), (phase, month))

    def test_luxembourg_dst_is_applied_to_scheduled_not_actual_clock(self):
        winter = e.parse_article(_article("2023-01-06", "FLASH", "2022-12"), "2023-01-06")
        summer = e.parse_article(_article("2026-10-02", "FLASH", "2026-09"), "2026-10-02")
        self.assertEqual(winter["scheduled_utc"], "2023-01-06T10:00:00Z")
        self.assertEqual(summer["scheduled_utc"], "2026-10-02T09:00:00Z")
        self.assertIn("NOT_ACTUAL", winter["clock_provenance"])

    def test_final_page_mentioning_flash_is_not_labeled_flash(self):
        parsed = e.parse_article(_article("2026-10-16", "FINAL", "2026-09"),
                                 "2026-10-16")
        self.assertEqual(parsed["phase"], "FINAL")

    def test_wrong_publication_date_and_product_code_are_rejected(self):
        page = _article("2023-01-06", "FLASH", "2022-12")
        wrong_label = page.replace(b"Euro indicators 6 January 2023",
                                   b"Euro indicators 7 January 2023")
        with self.assertRaisesRegex(ValueError, "PUBLICATION_DATE_UNATTESTED"):
            e.parse_article(wrong_label, "2023-01-06")
        wrong = page.replace(b"2-06012023-AP", b"2-05012023-AP")
        with self.assertRaisesRegex(ValueError, "PRODUCT_CODE_MISMATCH"):
            e.parse_article(wrong, "2023-01-06")

    def test_two_phase_claims_on_same_article_fail_closed(self):
        bad = _article("2023-01-06", "FLASH", "2022-12").replace(
            b"</body>", b"The euro area annual inflation rate was 2.5% "
            b"in December 2022.</body>")
        with self.assertRaisesRegex(ValueError, "RELEASE_PHASE_AMBIGUOUS"):
            e.parse_article(bad, "2023-01-06")

    def test_complete_92_original_articles_replay_and_tamper_guard(self):
        identity, source = _fixture()
        identity_bytes = (json.dumps(identity, sort_keys=True) + "\n").encode()
        pilot_keys = ["05012023", "17012023", "05102026", "17102026"]
        pilot_shas = {key: sha256(source[date(int(key[4:]), int(key[2:4]), int(key[:2]))
                                            .isoformat()]).hexdigest() for key in pilot_keys}
        with TemporaryDirectory() as td:
            root = Path(td)
            pilot, official = root / "pilot", root / "official"
            pilot.mkdir()
            for key in pilot_keys:
                day = date(int(key[4:]), int(key[2:4]), int(key[:2])).isoformat()
                (pilot / f"{key}.html").write_bytes(source[day])

            def getter(url):
                match = re.search(r"2-(\d{8})-ap$", url)
                key = match.group(1)
                return source[date(int(key[4:]), int(key[2:4]), int(key[:2])).isoformat()]

            with (patch.object(e, "ORIGINAL_REPORT_SHA", sha256(identity_bytes).hexdigest()),
                  patch.object(e, "PILOT_ORIGINAL_SHA", pilot_shas)):
                result = e.collect(identity_bytes, pilot, official, fetch=getter)
                self.assertEqual(result["official_article_count"], 92)
                self.assertEqual(result["counts_by_phase"], {"FINAL": 46, "FLASH": 46})
                report = e.replay(identity_bytes, official)
                self.assertEqual(report["reference_month_count"], 46)
                self.assertEqual(report["original_eurostat_page_count"], 92)
                self.assertFalse(report["backtest_news_filter_permitted"])
                self.assertFalse(report["actual_release_instant_attested"])
                target = official / "original_pages" / "05012023.html"
                target.write_bytes(target.read_bytes() + b"changed")
                with self.assertRaisesRegex(ValueError, "HASH_OR_IDENTITY_MISMATCH"):
                    e.replay(identity_bytes, official)

    def test_missing_reference_month_phase_never_passes(self):
        items = {"2023-01-06": {"phase": "FLASH", "reference_month": "2022-12"}}
        with self.assertRaisesRegex(ValueError, "REFERENCE_MONTH_PHASE_COVERAGE_INVALID"):
            e._phase_coverage(items)

    def test_source_report_mutation_rejected_by_sha(self):
        identity, _ = _fixture()
        with self.assertRaisesRegex(ValueError, "SOURCE_REPORT_SHA_MISMATCH"):
            e._report_observations(json.dumps(identity).encode())


if __name__ == "__main__":
    unittest.main()
