"""Offline fail-closed tests for the MT5 November 2025 BLS anomaly probe."""
import csv
from datetime import datetime, timedelta, timezone
from io import StringIO
import unittest

from analytics.historical_official_bls_probe import source_url
from analytics.mt5_calendar_dst_probe import HEADER
from analytics.mt5_calendar_nov2025_probe import ANCHORS, MARKER, analyze_nov2025
from analytics.mt5_calendar_utc_probe import Mt5UtcCalibrationError


class November2025ProbeTest(unittest.TestCase):
    def setUp(self):
        self.official = []
        self.rows = []
        for n, (day, code, prefix) in enumerate(ANCHORS, 1):
            utc = datetime.fromisoformat(day).replace(hour=13, minute=30, tzinfo=timezone.utc)
            offset = 3600 if day == "2025-11-20" else 7200
            server = (utc + timedelta(seconds=offset)).strftime("%Y.%m.%d %H:%M:%S")
            self.rows.append(["1", day.replace("-", "."), "USD", str(n), str(1000+n),
                              server, "0", code, "MT5 name"])
            self.official.append({"source": source_url(2025), "title": prefix + "test",
                                  "time_utc": utc.isoformat().replace("+00:00", "Z")})

    def _raw(self):
        out = StringIO(newline="")
        writer = csv.writer(out, lineterminator="\r\n")
        writer.writerow(HEADER)
        writer.writerows(self.rows)
        return out.getvalue().encode()

    def _validate(self, marker=MARKER, official=None):
        return analyze_nov2025(self._raw(), marker, self.official if official is None else official,
                               bls_sha="a"*64)

    def test_five_release_offsets_measured_not_assumed(self):
        report = self._validate()
        self.assertEqual(5, report["anchor_count"])
        self.assertEqual([3600, 7200], report["unique_observed_offsets_seconds"])
        self.assertFalse(report["historical_broker_timezone_policy_verified"])
        self.assertFalse(report["news_replay_or_pnl_backtest_permitted"])

    def test_missing_marker_or_row_fails_closed(self):
        with self.assertRaisesRegex(Mt5UtcCalibrationError, "COMPLETION_MISSING"):
            self._validate(marker=b"partial")
        self.rows.pop()
        with self.assertRaisesRegex(Mt5UtcCalibrationError, "ANCHOR_COUNT_INVALID"):
            self._validate()

    def test_unexpected_date_and_bls_event_fails_closed(self):
        self.rows[2][1] = "2025.11.26"
        with self.assertRaisesRegex(Mt5UtcCalibrationError, "ROW_IDENTITY_INVALID"):
            self._validate()
        self.rows[2][1] = "2025.11.25"
        official = self.official[:-1]
        with self.assertRaisesRegex(Mt5UtcCalibrationError, "BLS_ANCHOR_NOT_UNIQUE"):
            self._validate(official=official)

    def test_duplicate_value_and_fractional_offset_fails_closed(self):
        self.rows[1][3] = self.rows[0][3]
        with self.assertRaisesRegex(Mt5UtcCalibrationError, "DUPLICATE_VALUE"):
            self._validate()
        self.rows[1][3] = "2"
        self.rows[1][5] = "2025.11.20 14:31:00"
        with self.assertRaisesRegex(Mt5UtcCalibrationError, "OFFSET_INVALID"):
            self._validate()


if __name__ == "__main__":
    unittest.main()
