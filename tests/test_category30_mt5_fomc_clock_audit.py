"""Fail-closed contract of raw MT5/Fed FOMC official clock correlation."""
import csv
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from analytics.historical_official_fomc_probe import index_url
from analytics.mt5_calendar_fomc_clock_audit import (
    UtcEvidenceError, audit, official_from_snapshots,
)
from analytics.mt5_calendar_quarterly import RAW_HEADER


def row(day, time, code, value, *, mode="0"):
    year, month, _ = (int(x) for x in day.split("-"))
    return dict(schema_version="1", year=str(year), quarter=str((month-1)//3+1),
                month=str(month), source_currency="USD", value_id=str(value),
                event_id="123", server_time=day.replace("-", ".") + " " + time,
                importance_code="3", time_mode_code=mode,
                event_code=code, event_name="Synthetic MT5 event")


def source(rows):
    out = StringIO(newline="")
    writer = csv.DictWriter(out, RAW_HEADER, lineterminator="\r\n")
    writer.writeheader()
    writer.writerows(rows)
    raw = out.getvalue().encode()
    digest = sha256(raw).hexdigest()
    return raw, dict(schema="ALGIN_MT5_FULL_RAW_COLLECTION_V1",
                     combined_raw_sha256=digest, quarter_count=16, month_count=46,
                     month_currency_window_count=92, total_events=len(rows),
                     all_expected_raw_query_windows_completed=True,
                     utc_normalization_verified=False, backtest_permitted=False), digest


def fed(day="2023-02-01", utc="19:00:00", *, digest=None):
    return dict(title="Federal Reserve issues FOMC statement", agency="FED_FOMC",
                currency="USD", time_utc=day + "T" + utc + "Z",
                source="https://www.federalreserve.gov/newsevents/pressreleases/monetary"
                       + day.replace("-", "") + "a.htm",
                official_source_sha256=digest or "a"*64)


def run(rows, releases=None):
    raw, manifest, digest = source(rows)
    return audit(raw, manifest, [fed()] if releases is None else releases,
                 source_sha=digest,
                 official_proofs={str(y): {"index_sha256": "b"*64}
                                  for y in range(2023, 2027)})


class FomcClockAuditTests(unittest.TestCase):
    def test_statement_and_associated_rate_are_distinct_audited_codes(self):
        result = run([
            row("2023-02-01", "21:00:00", "fomc-meeting-statement", 101),
            row("2023-02-01", "21:00:00", "fed-interest-rate-decision", 102),
        ])
        self.assertEqual(result["official_fomc_release_days_in_scope"], 1)
        self.assertEqual(result["event_code_observed_offset_seconds_counts"], {"7200": 2})
        self.assertNotEqual(result["event_code_observations"][0]["identity_basis"],
                            result["event_code_observations"][1]["identity_basis"])
        self.assertFalse(result["news_filter_backtest_permitted"])
        self.assertFalse(result["blanket_two_hour_correction_approved"])

    def test_missing_code_does_not_copy_other_code(self):
        result = run([row("2023-02-01", "21:00:00", "fomc-meeting-statement", 101)])
        self.assertEqual(result["event_code_status_counts"], {
            "EXPECTED_MT5_CODE_ABSENT": 1, "FOMC_SOURCE_CORROBORATED_CLOCK": 1,
        })

    def test_nonexact_and_ambiguous_never_become_clock_anchors(self):
        result = run([
            row("2023-02-01", "21:00:00", "fomc-meeting-statement", 101, mode="1"),
            row("2023-02-01", "21:00:00", "fed-interest-rate-decision", 102),
            row("2023-02-01", "21:00:00", "fed-interest-rate-decision", 103),
        ])
        self.assertEqual(result["event_code_status_counts"], {
            "MT5_CODE_AMBIGUOUS": 1, "MT5_EVENT_TIME_NOT_EXACT": 1,
        })

    def test_non_whole_hour_remains_unverified(self):
        result = run([row("2023-02-01", "21:30:00", "fomc-meeting-statement", 101)])
        self.assertEqual(result["event_code_observations"][1]["status"],
                         "MT5_ANCHOR_CLOCK_NOT_WHOLE_HOUR")

    def test_duplicate_official_release_rejected(self):
        with self.assertRaisesRegex(UtcEvidenceError, "RELEASE_DAY_DUPLICATE"):
            run([row("2023-02-01", "21:00:00", "fomc-meeting-statement", 101)],
                [fed(), fed()])

    def test_raw_source_integrity_required(self):
        raw, manifest, digest = source([
            row("2023-02-01", "21:00:00", "fomc-meeting-statement", 101)])
        with self.assertRaisesRegex(UtcEvidenceError, "RAW_SHA_MISMATCH"):
            audit(raw, manifest, [fed()], source_sha="0"*64,
                  official_proofs={str(y): {} for y in range(2023, 2027)})

    def test_fed_source_digest_mismatch_is_hard_failure(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            snap = root / "snapshots"
            snap.mkdir()
            years = []
            for year in range(2023, 2027):
                index_raw = (f"<html><h2>{year} FOMC Press Releases</h2></html>").encode()
                name = f"fomc-{year}-index.html"
                (snap / name).write_bytes(index_raw)
                years.append(dict(year=year, index_url=index_url(year),
                                  index_sha256=sha256(index_raw).hexdigest(),
                                  statement_count=6, statement_sha256={}))
            (root / "report.json").write_text(json.dumps(dict(
                schema="CATEGORY30_OFFICIAL_FOMC_RESEARCH_PILOT_V1",
                research_only=True, net_pnl_backtest_permitted=False,
                historical_eur_usd_news_completeness_attested=False,
                annual_sources=years)), encoding="utf-8")
            (snap / "fomc-2023-index.html").write_bytes(b"tampered")
            with self.assertRaisesRegex(UtcEvidenceError, "INDEX_SHA_MISMATCH"):
                official_from_snapshots(root)

    def test_2026_november_outside_frozen_scope(self):
        result = run([row("2026-10-28", "20:00:00", "fomc-meeting-statement", 101)],
                     [fed("2026-10-28", "18:00:00"), fed("2026-12-09", "19:00:00")])
        self.assertEqual(result["official_fomc_release_days_in_scope"], 1)


if __name__ == "__main__":
    unittest.main()
