"""Fail-closed invariants for multi-month MT5 raw collection."""
import csv
from datetime import datetime
from io import StringIO
from pathlib import Path
import unittest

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
                            value_id=str(month * 10 + index + 1),
                            event_id=str(index + 1), server_time=start,
                            importance_code="3", time_mode_code="0",
                            event_code="test-release", event_name="Synthetic sample"))
    return windows, raw


def _analyze(windows, raw, marker=MARKER, year=2023, quarter=1):
    return analyze(_csv(RAW_HEADER, raw), _csv(WINDOWS_HEADER, windows), marker,
                   year=year, quarter=quarter)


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


if __name__ == "__main__":
    unittest.main()
