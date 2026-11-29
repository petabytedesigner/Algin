"""No-network tests for independent MT5/BLS server-clock cross-DST anchors."""
import csv
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from io import StringIO
import unittest

from analytics.historical_official_bls_probe import source_url
from analytics.mt5_calendar_dst_probe import ANCHORS_2023, DST_MARKER, HEADER, analyze_dst
from analytics.mt5_calendar_utc_probe import Mt5UtcCalibrationError


class Mt5DstProbeTest(unittest.TestCase):
    def setUp(self):
        self.rows = []
        self.official = []
        self.offsets = [7200, 7200, 7200, 10800, 10800, 10800, 7200, 7200]
        for index, ((day, code, title_prefix), offset) in enumerate(
            zip(ANCHORS_2023, self.offsets), start=1
        ):
            instant = datetime.fromisoformat(day).replace(
                hour=13, minute=30, tzinfo=timezone.utc
            )
            server = (instant + timedelta(seconds=offset)).replace(tzinfo=None)
            self.rows.append([
                "1", instant.strftime("%Y.%m.%d"), "USD", str(index), str(index + 800),
                server.strftime("%Y.%m.%d %H:%M:%S"), "0", code, "MT5 " + code,
            ])
            self.official.append({
                "source": source_url(2023), "title": title_prefix + "reference period",
                "time_utc": instant.isoformat().replace("+00:00", "Z"),
            })

    def _data(self):
        buff = StringIO(newline="")
        writer = csv.writer(buff, lineterminator="\r\n")
        writer.writerow(HEADER)
        writer.writerows(self.rows)
        return buff.getvalue().encode()

    def _run(self, *, marker=DST_MARKER, official=None, raw=None):
        blob = self._data() if raw is None else raw
        return analyze_dst(blob, marker, self.official if official is None else official,
                           mt5_raw_sha256=sha256(blob).hexdigest(),
                           bls_snapshot_sha256="a" * 64)

    def test_independent_anchor_offsets_are_measured_not_assumed(self):
        report = self._run()
        self.assertEqual(8, report["observed_anchor_count"])
        self.assertEqual(7200, report["observed_offset_seconds_by_day"]["2023-03-14"])
        self.assertEqual(10800, report["observed_offset_seconds_by_day"]["2023-04-07"])
        self.assertFalse(report["historical_server_timezone_rule_2023_2026_verified"])
        self.assertFalse(report["net_pnl_backtest_permitted"])

    def test_missing_ambiguous_and_bad_time_rejected(self):
        with self.assertRaisesRegex(Mt5UtcCalibrationError, "INCOMPLETE"):
            self._run(marker=b"partial")
        with self.assertRaisesRegex(Mt5UtcCalibrationError, "COUNT_MISMATCH"):
            self.rows.pop()
            self._run()

    def test_official_ambiguous_and_fractional_offset_rejected(self):
        with self.assertRaisesRegex(Mt5UtcCalibrationError, "AMBIGUOUS"):
            self._run(official=self.official + self.official[:1])
        self.rows[0][5] = "2023.03.10 15:31:00"
        with self.assertRaisesRegex(Mt5UtcCalibrationError, "OFFSET_INVALID"):
            self._run()

    def test_unexpected_event_and_bad_schema_rejected(self):
        self.rows[0][7] = "different-event"
        with self.assertRaisesRegex(Mt5UtcCalibrationError, "IDENTITY_INVALID"):
            self._run()
        self.rows[0][7] = ANCHORS_2023[0][1]
        lines = self._data().splitlines(keepends=True)
        with self.assertRaisesRegex(Mt5UtcCalibrationError, "SCHEMA_INVALID"):
            self._run(raw=b"other," + b"".join(lines))


if __name__ == "__main__":
    unittest.main()
