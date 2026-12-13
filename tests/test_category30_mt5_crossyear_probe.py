"""Offline regression for 2024–2026 official BLS/MT5 UTC correlation."""
import csv
from datetime import datetime, timedelta, timezone
from io import StringIO
import unittest

from analytics.historical_official_bls_probe import source_url
from analytics.mt5_calendar_crossyear_probe import (
    ANCHORS, BATCH_MARKER, BATCH_SIZE, HEADER, MARKER, PREFIX, YEARS,
    analyze_crossyear, merge_batches,
)
from analytics.mt5_calendar_utc_probe import Mt5UtcCalibrationError


class CrossYearUtcTest(unittest.TestCase):
    def setUp(self):
        self.records = []
        self.official = {year: [] for year in YEARS}
        for n, (day, code) in enumerate(ANCHORS, start=1):
            year = int(day[:4])
            reference = datetime.fromisoformat(day).replace(
                hour=13 if int(day[5:7]) in (1, 11) else 12,
                minute=30, tzinfo=timezone.utc,
            )
            # Synthetic brokers can differ by year; the validator must MEASURE,
            # rather than assume +2 or +3, even during DST transition weeks.
            offset = 7200 if year in (2024, 2026) else 10800
            server = (reference + timedelta(seconds=offset)).replace(tzinfo=None)
            self.records.append([
                "1", day.replace("-", "."), "USD", str(n), str(1000 + n),
                server.strftime("%Y.%m.%d %H:%M:%S"), "0", code, "MT5 Event",
            ])
            self.official[year].append({
                "source": source_url(year), "title": PREFIX[code] + "test period",
                "time_utc": reference.isoformat().replace("+00:00", "Z"),
            })

    def _csv(self):
        out = StringIO(newline="")
        writer = csv.writer(out, lineterminator="\r\n")
        writer.writerow(HEADER)
        writer.writerows(self.records)
        return out.getvalue().encode()

    def _run(self, *, marker=MARKER, official=None):
        return analyze_crossyear(self._csv(), marker, self.official if official is None else official,
                                 source_hashes={year: "a" * 64 for year in YEARS})

    def _batches(self):
        batches = {}
        for batch in range(4):
            out = StringIO(newline="")
            writer = csv.writer(out, lineterminator="\r\n")
            writer.writerow(HEADER)
            writer.writerows(self.records[batch * BATCH_SIZE:(batch + 1) * BATCH_SIZE])
            batches[batch] = (out.getvalue().encode(), BATCH_MARKER)
        return batches

    def test_four_complete_batches_merge_to_full_official_gate(self):
        merged = merge_batches(self._batches())
        self.assertEqual(self._csv(), merged)
        report = analyze_crossyear(merged, MARKER, self.official,
                                   source_hashes={year: "a" * 64 for year in YEARS})
        self.assertEqual(20, report["anchor_count"])

    def test_incomplete_or_unmarked_batch_fails_closed(self):
        batches = self._batches()
        batches.pop(3)
        with self.assertRaisesRegex(Mt5UtcCalibrationError, "BATCH_SET_INCOMPLETE"):
            merge_batches(batches)
        batches = self._batches()
        batches[1] = (batches[1][0], b"partial")
        with self.assertRaisesRegex(Mt5UtcCalibrationError, "BATCH_MARKER_MISSING"):
            merge_batches(batches)

    def test_missing_or_misordered_batch_row_fails_closed(self):
        batches = self._batches()
        raw, marker = batches[2]
        batches[2] = (raw.replace(b"2025.04.04", b"2025.04.05"), marker)
        with self.assertRaisesRegex(Mt5UtcCalibrationError, "BATCH_ANCHOR_MISMATCH"):
            merge_batches(batches)
        batches = self._batches()
        raw, marker = batches[2]
        batches[2] = (raw.splitlines(keepends=True)[0] + b"".join(raw.splitlines(keepends=True)[1:4]), marker)
        with self.assertRaisesRegex(Mt5UtcCalibrationError, "BATCH_COUNT_INVALID"):
            merge_batches(batches)

    def test_20_anchors_spanning_all_three_years(self):
        report = self._run()
        self.assertEqual(20, report["anchor_count"])
        self.assertEqual(3, len(report["bls_snapshot_sha256_by_year"]))
        self.assertEqual(7200, report["observed_server_minus_utc_seconds_by_day"]["2024-03-12"])
        self.assertEqual(10800, report["observed_server_minus_utc_seconds_by_day"]["2025-03-12"])
        self.assertFalse(report["observed_offsets_uniform"])
        self.assertEqual(7200, report["observed_offset_mode_seconds_not_a_timezone_rule"])
        self.assertIn("2025-03-12", report["days_differing_from_sample_mode"])
        self.assertIn("MULTIPLE_HISTORICAL_MT5_BLS_OFFSETS_REQUIRE_INVESTIGATION", report["blocking_reasons"])
        self.assertFalse(report["historical_server_timezone_rule_2023_2026_verified"])
        self.assertFalse(report["net_pnl_backtest_permitted"])

    def test_uniform_offsets_are_reported_without_unblocking_backtest(self):
        for row in self.records:
            if row[1].startswith("2025."):
                stamp = datetime.strptime(row[5], "%Y.%m.%d %H:%M:%S") - timedelta(hours=1)
                row[5] = stamp.strftime("%Y.%m.%d %H:%M:%S")
        report = self._run()
        self.assertTrue(report["observed_offsets_uniform"])
        self.assertEqual([], report["days_differing_from_sample_mode"])
        self.assertFalse(report["net_pnl_backtest_permitted"])

    def test_wrong_source_or_missing_year_fails(self):
        with self.assertRaisesRegex(Mt5UtcCalibrationError, "COMPLETION_MISSING"):
            self._run(marker=b"partial")
        official = {k: list(v) for k, v in self.official.items()}
        official[2025].pop()
        with self.assertRaisesRegex(Mt5UtcCalibrationError, "OFFICIAL_ANCHOR_MISSING"):
            self._run(official=official)

    def test_malformed_date_and_fractional_offset_fail(self):
        self.records[0][1] = "2024.01.06"
        with self.assertRaisesRegex(Mt5UtcCalibrationError, "IDENTITY_INVALID"):
            self._run()
        self.records[0][1] = "2024.01.05"
        self.records[0][5] = "2024.01.05 15:31:00"
        with self.assertRaisesRegex(Mt5UtcCalibrationError, "OFFSET_INVALID"):
            self._run()

    def test_incomplete_batch_and_duplicate_rejected(self):
        self.records.pop()
        with self.assertRaisesRegex(Mt5UtcCalibrationError, "COUNT_INVALID"):
            self._run()


if __name__ == "__main__":
    unittest.main()
