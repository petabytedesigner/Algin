"""Synthetic fail-closed checks for the full-period BLS/MT5 clock audit."""
import csv
from hashlib import sha256
from io import StringIO
import unittest

from analytics.historical_official_bls_probe import source_url
from analytics.mt5_calendar_quarterly import RAW_HEADER
from analytics.mt5_calendar_utc_audit import UtcEvidenceError, audit


def _row(day, clock, code, ident, *, time_mode="0"):
    year, month, _ = (int(x) for x in day.split("-"))
    return dict(schema_version="1", year=str(year), quarter=str((month-1)//3+1),
                month=str(month), source_currency="USD", value_id=str(ident),
                event_id="2", server_time=f"{day.replace('-', '.')} {clock}",
                importance_code="3", time_mode_code=time_mode,
                event_code=code, event_name="Synthetic named event")


def _input(rows):
    f = StringIO(newline="")
    writer = csv.DictWriter(f, RAW_HEADER, lineterminator="\r\n")
    writer.writeheader()
    writer.writerows(rows)
    raw = f.getvalue().encode()
    fingerprint = sha256(raw).hexdigest()
    manifest = dict(schema="ALGIN_MT5_FULL_RAW_COLLECTION_V1",
                    combined_raw_sha256=fingerprint,
                    quarter_count=16, month_count=46,
                    month_currency_window_count=92,
                    all_expected_raw_query_windows_completed=True,
                    utc_normalization_verified=False,
                    backtest_permitted=False,
                    total_events=len(rows))
    return raw, manifest, fingerprint


def _bls(year, day, title, clock="13:30:00"):
    return dict(source=source_url(year), title=title, time_utc=f"{day}T{clock}Z")


def _official(*events):
    return {year: [e for e in events if e["source"] == source_url(year)]
            for year in range(2023, 2027)}


def _audit(rows, official, *, source_sha=None, manifest_change=None):
    raw, manifest, correct = _input(rows)
    if manifest_change:
        manifest.update(manifest_change)
    return audit(raw, manifest, official,
                 {year: "a"*64 for year in range(2023, 2027)},
                 source_sha=correct if source_sha is None else source_sha)


class FullUtcAnchorAuditTests(unittest.TestCase):
    def test_mixed_offsets_are_recorded_not_rewritten(self):
        rows = [
            _row("2023-01-06", "15:30:00", "nonfarm-payrolls", 101),
            _row("2023-01-12", "14:30:00", "consumer-price-index-mm", 102),
            _row("2023-01-18", "13:30:00", "producer-price-index-mm", 103),
        ]
        official = _official(
            _bls(2023, "2023-01-06", "Employment Situation for December 2022"),
            _bls(2023, "2023-01-12", "Consumer Price Index for December 2022"),
            _bls(2023, "2023-01-18", "Producer Price Index for December 2022"),
        )
        result = _audit(rows, official)
        self.assertEqual(result["observed_offset_seconds_counts"],
                         {"0": 1, "3600": 1, "7200": 1})
        self.assertEqual(result["per_month"][0]["status"],
                         "BLS_ANCHOR_OFFSETS_MIXED")
        self.assertFalse(result["blanket_two_hour_correction_approved"])
        self.assertFalse(result["news_filter_backtest_permitted"])

    def test_cpi_alternative_not_promoted_to_exact_code(self):
        rows = [_row("2025-12-18", "15:30:00", "consumer-price-index", 31)]
        official = _official(
            _bls(2025, "2025-12-18", "Consumer Price Index for November 2025"),
        )
        result = _audit(rows, official)
        anchor = result["anchors"][0]
        self.assertEqual(anchor["status"], "EXPECTED_MT5_CODE_ABSENT")
        self.assertIsNone(anchor["server_minus_official_utc_seconds"])
        self.assertEqual(anchor["related_cpi_source_variants_not_aliases"][0]["event_code"],
                         "consumer-price-index")

    def test_related_cpi_clocks_can_disagree_on_same_day(self):
        rows = [
            _row("2026-07-14", "12:30:00", "consumer-price-index-mm", 41),
            _row("2026-07-14", "14:30:00", "consumer-price-index", 42),
        ]
        official = _official(_bls(2026, "2026-07-14",
                                  "Consumer Price Index for June 2026", "12:30:00"))
        result = _audit(rows, official)
        self.assertEqual(result["related_cpi_codes_with_divergent_clock_days"],
                         ["2026-07-14"])
        self.assertEqual(result["anchors"][0]["server_minus_official_utc_seconds"], 0)
        self.assertEqual(len(result["anchors"][0]["related_cpi_distinct_server_clocks"]), 2)

    def test_nonexact_time_mode_is_not_confirmed_as_utc(self):
        rows = [_row("2023-01-06", "15:30:00", "nonfarm-payrolls", 101,
                     time_mode="3")]
        official = _official(
            _bls(2023, "2023-01-06", "Employment Situation for December 2022"))
        result = _audit(rows, official)
        self.assertEqual(result["anchors"][0]["status"], "MT5_EVENT_TIME_NOT_EXACT")
        self.assertEqual(result["observed_offset_seconds_counts"], {})

    def test_ambiguous_source_codes_are_not_resolved_by_first_match(self):
        rows = [_row("2023-01-06", "15:30:00", "nonfarm-payrolls", 101),
                _row("2023-01-06", "15:30:00", "nonfarm-payrolls", 102)]
        official = _official(
            _bls(2023, "2023-01-06", "Employment Situation for December 2022"))
        result = _audit(rows, official)
        self.assertEqual(result["anchors"][0]["status"], "MT5_CODE_AMBIGUOUS")

    def test_unusual_minutes_do_not_establish_hour_offset(self):
        rows = [_row("2023-01-06", "15:31:00", "nonfarm-payrolls", 101)]
        official = _official(
            _bls(2023, "2023-01-06", "Employment Situation for December 2022"))
        result = _audit(rows, official)
        self.assertEqual(result["anchors"][0]["status"],
                         "MT5_ANCHOR_CLOCK_NOT_WHOLE_HOUR")

    def test_wrong_source_digest_rejected(self):
        rows = [_row("2023-01-06", "15:30:00", "nonfarm-payrolls", 101)]
        official = _official(
            _bls(2023, "2023-01-06", "Employment Situation for December 2022"))
        with self.assertRaisesRegex(UtcEvidenceError, "RAW_SHA_MISMATCH"):
            _audit(rows, official, source_sha="0"*64)

    def test_manifest_with_fake_verified_utc_rejected(self):
        rows = [_row("2023-01-06", "15:30:00", "nonfarm-payrolls", 101)]
        official = _official(
            _bls(2023, "2023-01-06", "Employment Situation for December 2022"))
        with self.assertRaisesRegex(UtcEvidenceError, "MANIFEST_INVALID"):
            _audit(rows, official,
                   manifest_change={"utc_normalization_verified": True})

    def test_missing_bls_year_rejected(self):
        rows = [_row("2023-01-06", "15:30:00", "nonfarm-payrolls", 101)]
        raw, manifest, digest = _input(rows)
        with self.assertRaisesRegex(UtcEvidenceError, "YEARS_INCOMPLETE"):
            audit(raw, manifest, {2023: []}, {2023: "a"*64}, source_sha=digest)

    def test_duplicate_official_release_day_and_code_rejected(self):
        rows = [_row("2023-01-06", "15:30:00", "nonfarm-payrolls", 101)]
        official = _bls(2023, "2023-01-06", "Employment Situation for December 2022")
        with self.assertRaisesRegex(UtcEvidenceError, "SAME_DAY_DUPLICATE"):
            _audit(rows, _official(official, official))

    def test_after_frozen_october_2026_is_not_part_of_audit(self):
        rows = [_row("2026-10-02", "14:30:00", "nonfarm-payrolls", 101)]
        official = _official(
            _bls(2026, "2026-10-02", "Employment Situation for September 2026", "12:30:00"),
            _bls(2026, "2026-11-06", "Employment Situation for October 2026", "13:30:00"),
        )
        result = _audit(rows, official)
        self.assertEqual(result["official_watchlist_release_count_in_scope"], 1)
        self.assertEqual(result["month_count"], 46)


if __name__ == "__main__":
    unittest.main()
