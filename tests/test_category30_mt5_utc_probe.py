"""Offline cross-source UTC anchor tests; no MT5 or BLS network access."""
import csv
from datetime import datetime, timezone
from io import StringIO
from pathlib import Path
import tempfile
import unittest

from analytics.historical_official_bls_probe import source_url
from analytics.mt5_calendar_raw_probe import MARKER, HEADER
from analytics.mt5_calendar_utc_probe import (
    ANCHORS, Mt5UtcCalibrationError, _write_new, calibrate, verify_bls_snapshot,
)


class Mt5UtcProbeTest(unittest.TestCase):
    def setUp(self):
        official_names = {
            "nonfarm-payrolls": (6, "Employment Situation for December 2022"),
            "consumer-price-index-mm": (12, "Consumer Price Index for December 2022"),
            "producer-price-index-mm": (18, "Producer Price Index for December 2022"),
            "employment-cost-index-qq": (31, "Employment Cost Index for Fourth Quarter 2022"),
        }
        self.rows = []
        self.bls = []
        for idx, (code, (day, title)) in enumerate(official_names.items(), 1):
            self.rows.append(["1", "USD", str(idx), str(800 + idx),
                              f"2023.01.{day:02d} 15:30:00", "3", "0", code, title])
            self.bls.append({
                "title": title, "source": source_url(2023),
                "time_utc": f"2023-01-{day:02d}T13:30:00Z",
            })
        self.rows.append(["1", "EUR", "999", "9990", "2023.01.20 12:00:00",
                          "2", "0", "other-eur-event", "Other EUR event"])
        self.rows.append(["1", "EUR", "1000", "9991", "2023.01.02 02:00:00",
                          "0", "1", "holiday", "Holiday"])

    def _data(self):
        output = StringIO(newline="")
        writer = csv.writer(output, lineterminator="\r\n")
        writer.writerow(HEADER)
        writer.writerows(self.rows)
        return output.getvalue().encode()

    def _calibrate(self, *, source=None, marker=MARKER, digest="a" * 64):
        return calibrate(self._data(), marker, self.bls if source is None else source,
                         bls_snapshot_sha256=digest)

    def test_four_independent_anchors_calibrate_provisional_january_only(self):
        report, candidate = self._calibrate()
        self.assertEqual(4, report["anchor_count"])
        self.assertEqual(4, len(ANCHORS))
        self.assertEqual(7200, report["candidate_server_minus_utc_seconds_jan2023"])
        self.assertEqual(5, report["utc_candidate_row_count"])
        self.assertEqual(1, report["non_exact_time_rows_without_utc"])
        self.assertFalse(report["historical_server_timezone_rule_2023_2026_verified"])
        self.assertFalse(report["net_pnl_backtest_permitted"])
        rows = list(csv.DictReader(StringIO(candidate.decode())))
        self.assertEqual("2023-01-06T13:30:00Z", rows[0]["candidate_utc"])
        self.assertEqual("DIRECT_BLS_ANCHOR", rows[0]["utc_evidence_status"])
        self.assertEqual("2023-01-20T10:00:00Z", rows[4]["candidate_utc"])
        self.assertEqual("PROVISIONAL_INFERRED_OFFSET", rows[4]["utc_evidence_status"])
        self.assertEqual("", rows[5]["candidate_utc"])
        self.assertEqual("NON_EXACT_EVENT_TIME_NO_UTC", rows[5]["utc_evidence_status"])

    def test_disagreeing_hourly_offsets_fail_closed(self):
        events = [dict(x) for x in self.bls]
        events[0]["time_utc"] = "2023-01-06T14:30:00Z"
        with self.assertRaisesRegex(Mt5UtcCalibrationError, "OFFSETS_CONFLICT"):
            self._calibrate(source=events)

    def test_fractional_offset_and_missing_anchor_fail_closed(self):
        events = [dict(x) for x in self.bls]
        events[0]["time_utc"] = "2023-01-06T13:00:00Z"
        with self.assertRaisesRegex(Mt5UtcCalibrationError, "OFFSET_INVALID"):
            self._calibrate(source=events)
        with self.assertRaisesRegex(Mt5UtcCalibrationError, "MISSING_OR_AMBIGUOUS"):
            self._calibrate(source=self.bls[:-1])
        with self.assertRaisesRegex(Mt5UtcCalibrationError, "MISSING_OR_AMBIGUOUS"):
            self._calibrate(source=self.bls + self.bls[:1])

    def test_missing_csv_marker_or_provenance_fails(self):
        with self.assertRaises(ValueError):
            self._calibrate(marker=b"partial")
        with self.assertRaisesRegex(Mt5UtcCalibrationError, "HASH_INVALID"):
            self._calibrate(digest="INVALID")

    def test_pinned_source_bytes_must_match_before_parse(self):
        self.assertEqual("ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad",
                         verify_bls_snapshot(b"abc", "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"))
        with self.assertRaisesRegex(Mt5UtcCalibrationError, "SHA256_MISMATCH"):
            verify_bls_snapshot(b"altered", "a" * 64)

    def test_output_must_not_overwrite_existing_evidence(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "one.txt"
            _write_new(target, b"first")
            with self.assertRaisesRegex(Mt5UtcCalibrationError, "ALREADY_EXISTS"):
                _write_new(target, b"second")
            self.assertEqual(b"first", target.read_bytes())


if __name__ == "__main__":
    unittest.main()
