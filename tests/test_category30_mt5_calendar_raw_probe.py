"""Category 30 read-only MT5 export schema and evidence-gate regression tests."""
import csv
import io
import unittest

from analytics.mt5_calendar_raw_probe import (
    HEADER, MARKER, Mt5CalendarEvidenceError, analyze,
)


START = "2023.01.01 00:00:00"
END = "2023.02.01 00:00:00"


def make_raw(*, rows=None):
    if rows is None:
        rows = [
            ["1", "USD", "1", "101", "2023.01.06 15:30:00", "3", "0", "NFP", "US Employment Situation"],
            ["1", "EUR", "2", "202", "2023.01.12 10:00:00", "2", "0", "EU", "European release"],
        ]
    out = io.StringIO(newline="")
    writer = csv.writer(out, lineterminator="\r\n")
    writer.writerow(HEADER)
    writer.writerows(rows)
    return out.getvalue().encode("utf-8")


def inspect(raw=None, marker=MARKER):
    return analyze(make_raw() if raw is None else raw, marker, start=START, end=END)


class Mt5CalendarRawProbeTest(unittest.TestCase):
    def test_valid_rows_are_research_only_not_utc(self):
        report = inspect()
        self.assertEqual(report["currencies"], {"USD": 1, "EUR": 1})
        self.assertFalse(report["historical_server_to_utc_offsets_verified"])
        self.assertFalse(report["historical_eur_usd_news_completeness_attested"])
        self.assertFalse(report["net_pnl_backtest_permitted"])

    def test_missing_or_wrong_completion_marker_rejected(self):
        for marker in (b"", b"INCOMPLETE\n", MARKER + b"EXTRA"):
            with self.subTest(marker=marker), self.assertRaisesRegex(
                Mt5CalendarEvidenceError, "MT5_EXPORT_NOT_COMPLETED"
            ):
                inspect(marker=marker)

    def test_missing_currency_is_not_no_news(self):
        rows = [["1", "USD", "1", "101", "2023.01.06 15:30:00", "3", "0", "NFP", "US Employment Situation"]]
        with self.assertRaisesRegex(Mt5CalendarEvidenceError, "BOTH_CURRENCIES_REQUIRED"):
            inspect(make_raw(rows=rows))

    def test_duplicate_identity_is_rejected(self):
        rows = [
            ["1", "USD", "1", "101", "2023.01.06 15:30:00", "3", "0", "NFP", "US Employment Situation"],
            ["1", "USD", "1", "202", "2023.01.07 15:30:00", "2", "0", "EU", "Another event"],
            ["1", "EUR", "3", "202", "2023.01.12 10:00:00", "2", "0", "EU", "European release"],
        ]
        with self.assertRaisesRegex(Mt5CalendarEvidenceError, "DUPLICATE_VALUE"):
            inspect(make_raw(rows=rows))

    def test_bad_date_and_out_of_range_are_rejected(self):
        for timestamp in ("2023-01-06T13:30:00Z", "2024.01.06 15:30:00", "2023.02.01 00:00:00"):
            rows = [
                ["1", "USD", "1", "101", timestamp, "3", "0", "NFP", "US Employment Situation"],
                ["1", "EUR", "2", "202", "2023.01.12 10:00:00", "2", "0", "EU", "European release"],
            ]
            with self.subTest(timestamp=timestamp), self.assertRaises(Mt5CalendarEvidenceError):
                inspect(make_raw(rows=rows))

    def test_unknown_importance_and_format_are_rejected(self):
        for importance in ("High", "4", "-1", ""):
            rows = [
                ["1", "USD", "1", "101", "2023.01.06 15:30:00", importance, "0", "NFP", "US Employment Situation"],
                ["1", "EUR", "2", "202", "2023.01.12 10:00:00", "2", "0", "EU", "European release"],
            ]
            with self.subTest(importance=importance), self.assertRaisesRegex(
                Mt5CalendarEvidenceError, "IMPORTANCE_UNKNOWN"
            ):
                inspect(make_raw(rows=rows))

    def test_quoted_event_names_are_preserved(self):
        rows = [
            ["1", "USD", "1", "101", "2023.01.06 15:30:00", "3", "0", "NFP", 'Employment, "revised"'],
            ["1", "EUR", "2", "202", "2023.01.12 10:00:00", "3", "1", "EU", "European release"],
        ]
        report = inspect(make_raw(rows=rows))
        self.assertEqual(report["non_exact_time_mode_count"], 1)
        self.assertEqual(report["high_importance_counts"], {"USD": 1, "EUR": 1})

    def test_schema_and_invalid_bytes_fail_closed(self):
        with self.assertRaisesRegex(Mt5CalendarEvidenceError, "SCHEMA_INVALID"):
            inspect(b"event,when\nNFP,2023-01-01\n")
        with self.assertRaisesRegex(Mt5CalendarEvidenceError, "ENCODING_INVALID"):
            inspect(b"\xff\xfe\x00")


if __name__ == "__main__":
    unittest.main()
