"""Offline ECB primary-page provenance and explicit non-attested clock tests."""
import csv
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from analytics import mt5_calendar_ecb_policy_audit as ecb
from analytics.mt5_calendar_quarterly import RAW_HEADER


def policy_html():
    return ("<html><h1>New times for ECB’s monetary policy decisions and press conference"
            "</h1><p>27 June 2022</p><p>At 14:15 CET, with a press conference"
            " 14:45 CET and related documents 15:00 CET.</p></html>").encode()


def release_html(day, *, title="Monetary policy decisions", published_day=None):
    d = published_day or day
    from datetime import date
    date_label = date.fromisoformat(d).strftime("%d %B %Y").lstrip("0")
    return (f"<html><h1>{title}</h1><p>{date_label}</p>"
            "<p>The Governing Council today decided on key rates.</p></html>").encode()


def fake_fetch(url):
    if url == ecb.POLICY_URL:
        return policy_html()
    for day in ecb.RELEASES:
        if url == ecb.release_url(day):
            return release_html(day)
    raise AssertionError("unexpected URL " + url)


def row(day, code, ident, *, server="15:15:00", mode="0"):
    year, month, _ = (int(x) for x in day.split("-"))
    return dict(schema_version="1", year=str(year), quarter=str((month-1)//3+1),
                month=str(month), source_currency="EUR", value_id=str(ident),
                event_id="8877", server_time=day.replace("-", ".") + " " + server,
                importance_code="3", time_mode_code=mode,
                event_code=code, event_name="ECB test event")


def inputs(rows):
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


class EcbSourceTests(unittest.TestCase):
    def test_all_31_primary_press_release_urls_are_date_pinned(self):
        self.assertEqual(len(ecb.RELEASES), 31)
        self.assertEqual({y: sum(d.startswith(y) for d in ecb.RELEASES)
                          for y in ("2023", "2024", "2025", "2026")},
                         {"2023": 8, "2024": 8, "2025": 8, "2026": 7})
        for day in ecb.RELEASES:
            self.assertTrue(ecb.release_url(day).startswith("https://www.ecb.europa.eu/"))

    def test_wrong_ecb_source_identity_or_day_rejected(self):
        day = "2023-02-02"
        for raw in (b"", release_html(day, title="Different press release"),
                    release_html(day, published_day="2023-02-03")):
            with self.subTest(raw=raw[:30]):
                with self.assertRaises(ecb.EcbEvidenceError):
                    ecb.verify_release(raw, day)
        with self.assertRaises(ecb.EcbEvidenceError):
            ecb.verify_policy(policy_html().replace(b"15:00 CET", b"later"))

    def test_official_collection_is_original_html_and_sha_pinned(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            manifest = ecb.collect(root, getter=fake_fetch)
            self.assertEqual(manifest["official_decision_page_count"], 31)
            self.assertFalse(manifest["actual_release_second_verified"])
            self.assertEqual(ecb.official_from_snapshots(root), manifest)
            target = root / "snapshots" / "ecb-2023-02-02.html"
            target.write_bytes(release_html("2023-02-02") + b"<p>tamper</p>")
            with self.assertRaisesRegex(ecb.EcbEvidenceError, "SHA_OR_SOURCE_MISMATCH"):
                ecb.official_from_snapshots(root)

    def test_no_redirects_or_unapproved_url(self):
        for url in ("http://www.ecb.europa.eu/", "https://evil.example/a",
                    ecb.POLICY_URL + "?redirect=true"):
            with self.subTest(url=url):
                with self.assertRaises(ecb.EcbEvidenceError):
                    ecb._allowed(url)

    def test_genuine_separate_ecb_codes_not_assumed_equivalent(self):
        self.assertIn("ecb-monetary-policy-statement", ecb.EXCLUDED_CODES)
        self.assertIn("ecb-monetary-policy-press-conference", ecb.EXCLUDED_CODES)
        self.assertNotIn("ecb-monetary-policy-statement", ecb.RATE_CODES)

    def test_winter_and_summer_follow_civil_clock_hypothesis_only(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            official = ecb.collect(root, getter=fake_fetch)
            rows = [row("2023-02-02", "ecb-interest-rate-decision", 101,
                        server="15:15:00"),
                    row("2023-06-15", "ecb-interest-rate-decision", 102,
                        server="14:15:00")]
            raw, manifest, digest = inputs(rows)
            result = ecb.audit(raw, manifest, mt5_source_sha=digest,
                               official_manifest=official)
            self.assertEqual(result["observed_hypothetical_offset_seconds_counts"],
                             {"7200": 2})
            self.assertEqual(result["status_counts"]["EXPECTED_MT5_RATE_CODE_ABSENT"],
                             31*3-2)
            self.assertFalse(result["exact_actual_publication_instant_attested"])
            self.assertFalse(result["general_mt5_utc_normalization_verified"])
            self.assertFalse(result["news_filter_backtest_permitted"])

    def test_ambiguous_and_nonexact_source_clocks_are_not_attested(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            official = ecb.collect(root, getter=fake_fetch)
            rows = [row("2023-02-02", "ecb-interest-rate-decision", 101, mode="2"),
                    row("2023-02-02", "ecb-deposit-rate-decision", 102),
                    row("2023-02-02", "ecb-deposit-rate-decision", 103)]
            raw, manifest, digest = inputs(rows)
            result = ecb.audit(raw, manifest, mt5_source_sha=digest,
                               official_manifest=official)
            self.assertEqual(result["status_counts"]["MT5_RATE_CODE_AMBIGUOUS"], 1)
            self.assertEqual(result["status_counts"]["MT5_RATE_EVENT_TIME_NOT_EXACT"], 1)

    def test_modified_source_hash_causes_hard_fail(self):
        raw, manifest, _ = inputs([row("2023-02-02", "ecb-interest-rate-decision", 101)])
        with self.assertRaisesRegex(ecb.UtcEvidenceError, "RAW_SHA_MISMATCH"):
            ecb.audit(raw, manifest, mt5_source_sha="0"*64,
                      official_manifest={"decisions": {d: {} for d in ecb.RELEASES}})


if __name__ == "__main__":
    unittest.main()
