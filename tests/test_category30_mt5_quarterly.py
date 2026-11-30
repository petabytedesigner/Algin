"""Fail-closed invariants for multi-month MT5 raw collection."""
import csv
from datetime import datetime
from io import StringIO
import json
from pathlib import Path
import tempfile
import unittest

from analytics.mt5_calendar_full_coverage import QUARTERS, combine, load_artifacts
from analytics.mt5_calendar_quarterly import (
    MARKER, RAW_HEADER, WINDOWS_HEADER, QuarterEvidenceError, analyze,
)


def _csv(header, records):
    buf = StringIO(newline="")
    writer = csv.DictWriter(buf, fieldnames=header, lineterminator="\r\n")
    writer.writeheader()
    writer.writerows(records)
    return buf.getvalue().encode()


def _quarter(year=2023, quarter=1):
    months = [10] if (year, quarter) == (2026, 4) else list(range(3*quarter-2, 3*quarter+1))
    windows, raw = [], []
    for month in months:
        start = datetime(year, month, 1).strftime("%Y.%m.%d %H:%M:%S")
        next_year, next_month = ((year+1, 1) if month == 12 else (year, month+1))
        end = datetime(next_year, next_month, 1).strftime("%Y.%m.%d %H:%M:%S")
        for index, currency in enumerate(("USD", "EUR")):
            windows.append(dict(year=str(year), quarter=str(quarter), month=str(month),
                                source_currency=currency, range_start_server=start,
                                range_end_server=end, returned_count="1", error_code="0"))
            raw.append(dict(schema_version="1", year=str(year), quarter=str(quarter),
                            month=str(month), source_currency=currency,
                            value_id=str(year * 1000 + month * 10 + index + 1),
                            event_id=str(index + 1), server_time=start,
                            importance_code="3", time_mode_code="0",
                            event_code="test-release", event_name="Synthetic sample"))
    return windows, raw


def _analyze(windows, raw, marker=MARKER, year=2023, quarter=1):
    return analyze(_csv(RAW_HEADER, raw), _csv(WINDOWS_HEADER, windows), marker,
                   year=year, quarter=quarter)


def _all_shards():
    shards = {}
    for year, quarter in QUARTERS:
        windows, raw = _quarter(year, quarter)
        rb, wb = _csv(RAW_HEADER, raw), _csv(WINDOWS_HEADER, windows)
        report = analyze(rb, wb, MARKER, year=year, quarter=quarter)
        shards[(year, quarter)] = (rb, wb, MARKER, report)
    return shards


class QuarterEvidenceTests(unittest.TestCase):
    def test_exporter_is_bounded_and_read_only(self):
        source = (Path(__file__).resolve().parents[1] /
                  "research/mt5_calendar/AlginCalendarQuarterly.mq5").read_text()
        for required in ("CalendarValueHistory", "ACCOUNT_TRADE_MODE_DEMO",
                         "EXPORT_YEAR 2023", "EXPORT_QUARTER 1",
                         "MT5_QUARTER_INCOMPLETE_NO_MARKER",
                         "ALGIN_MT5_QUARTER_COMPLETE_V1"):
            self.assertIn(required, source)
        for forbidden in ("OrderSend(", "OrderCheck(", "WebRequest(",
                          "FileDelete(RAW_CSV", "FileDelete(WINDOWS_CSV"):
            self.assertNotIn(forbidden, source)

    def test_exporter_contract_uses_exact_raw_headers(self):
        source = (Path(__file__).resolve().parents[1] /
                  "research/mt5_calendar/AlginCalendarQuarterly.mq5").read_text()
        self.assertIn(",".join(RAW_HEADER), source)
        self.assertIn(",".join(WINDOWS_HEADER), source)

    def test_completed_three_months_both_currencies_is_research_only(self):
        windows, raw = _quarter()
        report = _analyze(windows, raw)
        self.assertEqual(report["total_events"], 6)
        self.assertEqual(report["months"], [1, 2, 3])
        self.assertEqual(report["range_end_exclusive_server"], "2023.04.01 00:00:00")
        self.assertFalse(report["net_pnl_backtest_permitted"])
        self.assertFalse(report["utc_normalization_verified"])

    def test_2026_q4_ends_october_not_november(self):
        windows, raw = _quarter(2026, 4)
        report = _analyze(windows, raw, year=2026, quarter=4)
        self.assertEqual(report["months"], [10])
        self.assertEqual(report["range_end_exclusive_server"], "2026.11.01 00:00:00")

    def test_missing_marker_rejected(self):
        windows, raw = _quarter()
        with self.assertRaisesRegex(QuarterEvidenceError, "NOT_COMPLETED"):
            _analyze(windows, raw, b"")

    def test_missing_currency_window_rejected(self):
        windows, raw = _quarter()
        with self.assertRaisesRegex(QuarterEvidenceError, "WINDOW_MISSING"):
            _analyze(windows[:-1], raw)

    def test_silent_zero_result_rejected(self):
        windows, raw = _quarter()
        windows[0]["returned_count"] = "0"
        with self.assertRaisesRegex(QuarterEvidenceError, "INTEGER_INVALID"):
            _analyze(windows, raw)

    def test_nonzero_api_error_rejected(self):
        windows, raw = _quarter()
        windows[0]["error_code"] = "5401"
        with self.assertRaisesRegex(QuarterEvidenceError, "API_FAILURE"):
            _analyze(windows, raw)

    def test_duplicate_month_currency_window_rejected(self):
        windows, raw = _quarter()
        with self.assertRaisesRegex(QuarterEvidenceError, "UNEXPECTED_OR_DUPLICATE"):
            _analyze(windows + [windows[0]], raw)

    def test_partial_result_mismatch_rejected(self):
        windows, raw = _quarter()
        windows[0]["returned_count"] = "2"
        with self.assertRaisesRegex(QuarterEvidenceError, "COUNTS_MISMATCH"):
            _analyze(windows, raw)

    def test_duplicate_value_identity_rejected(self):
        windows, raw = _quarter()
        raw[2]["value_id"] = raw[0]["value_id"]
        with self.assertRaisesRegex(QuarterEvidenceError, "DUPLICATE_VALUE_ID"):
            _analyze(windows, raw)

    def test_event_outside_month_rejected(self):
        windows, raw = _quarter()
        raw[0]["server_time"] = "2023.04.01 00:00:00"
        with self.assertRaisesRegex(QuarterEvidenceError, "OUTSIDE_WINDOW"):
            _analyze(windows, raw)

    def test_unverifiable_impact_rejected(self):
        windows, raw = _quarter()
        raw[0]["importance_code"] = "HIGH"
        with self.assertRaisesRegex(QuarterEvidenceError, "IMPORTANCE_UNVERIFIED"):
            _analyze(windows, raw)

    def test_untimed_is_preserved_but_not_reinterpreted(self):
        windows, raw = _quarter()
        raw[0]["time_mode_code"] = "3"
        report = _analyze(windows, raw)
        self.assertEqual(report["untimed_event_count"], 1)
        self.assertFalse(report["utc_normalization_verified"])

    def test_unexpected_scope_rejected(self):
        windows, raw = _quarter()
        with self.assertRaisesRegex(QuarterEvidenceError, "SCOPE_INVALID"):
            _analyze(windows, raw, year=2027)

    def test_unexpected_month_rejected(self):
        windows, raw = _quarter()
        raw[0]["month"] = "11"
        with self.assertRaisesRegex(QuarterEvidenceError, "EVENT_WINDOW_UNEXPECTED"):
            _analyze(windows, raw)

    def test_missing_event_rejected_even_if_query_count_claims_one(self):
        windows, raw = _quarter()
        with self.assertRaisesRegex(QuarterEvidenceError, "COUNTS_MISMATCH"):
            _analyze(windows, raw[:-1])

    def test_full_coverage_requires_exactly_46_months_and_16_sources(self):
        manifest, merged = combine(_all_shards())
        self.assertEqual(manifest["month_count"], 46)
        self.assertEqual(manifest["month_currency_window_count"], 92)
        self.assertEqual(manifest["quarter_count"], 16)
        self.assertEqual(manifest["total_events"], 92)
        self.assertTrue(merged.startswith(",".join(RAW_HEADER).encode()))
        self.assertFalse(manifest["utc_normalization_verified"])
        self.assertFalse(manifest["backtest_permitted"])

    def test_full_coverage_rejects_missing_quarter(self):
        shards = _all_shards()
        del shards[(2025, 2)]
        with self.assertRaisesRegex(QuarterEvidenceError, "COVERAGE_INCOMPLETE"):
            combine(shards)

    def test_full_coverage_rejects_mismatched_report(self):
        shards = _all_shards()
        raw, windows, marker, report = shards[(2024, 1)]
        altered = dict(report, total_events=999)
        shards[(2024, 1)] = (raw, windows, marker, altered)
        with self.assertRaisesRegex(QuarterEvidenceError, "SOURCE_REPORT_MISMATCH"):
            combine(shards)

    def test_full_coverage_rejects_cross_quarter_duplicate_value(self):
        shards = _all_shards()
        other_raw, _, _, _ = shards[(2023, 1)]
        original = list(csv.DictReader(other_raw.decode().splitlines()))[0]["value_id"]
        windows, raw = _quarter(2024, 1)
        raw[0]["value_id"] = original
        rb, wb = _csv(RAW_HEADER, raw), _csv(WINDOWS_HEADER, windows)
        shards[(2024, 1)] = (rb, wb, MARKER,
                             analyze(rb, wb, MARKER, year=2024, quarter=1))
        with self.assertRaisesRegex(QuarterEvidenceError, "DUPLICATE_EVENT_VALUE"):
            combine(shards)

    def test_full_loader_requires_every_exact_artifact_directory(self):
        with tempfile.TemporaryDirectory() as location:
            root = Path(location)
            for (year, quarter), (raw, windows, marker, report) in _all_shards().items():
                item = root / f"category30-mt5-quarter-{year}-q{quarter}-777"
                item.mkdir()
                (item / "algin_mt5_quarter_raw.csv").write_bytes(raw)
                (item / "algin_mt5_quarter_windows.csv").write_bytes(windows)
                (item / "algin_mt5_quarter.complete").write_bytes(marker)
                (item / "quarterly-report.json").write_text(json.dumps(report))
            loaded = load_artifacts(root, run_id="777")
            self.assertEqual(len(loaded), 16)
            self.assertEqual(combine(loaded)[0]["month_count"], 46)
            with self.assertRaisesRegex(QuarterEvidenceError, "ARTIFACT_SET_INCOMPLETE"):
                load_artifacts(root, run_id="778")


if __name__ == "__main__":
    unittest.main()
