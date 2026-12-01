"""A finished verification assessment must never be mistaken for GO."""
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from analytics import mt5_calendar_p003_final_verdict as gate


def _row(ident, *, currency="USD", code="nonfarm-payrolls", mode="0",
         impact="3", clock="2023.01.06 15:30:00"):
    return {"value_id": str(ident), "source_currency": currency,
            "event_id": "840030016", "event_code": code, "server_time": clock,
            "importance_code": impact, "time_mode_code": mode}


def _bls_anchor(ident, *, code="nonfarm-payrolls", clock="2023.01.06 15:30:00"):
    return {"status": "BLS_EXACT_ANCHOR", "mt5_value_id": str(ident),
            "mt5_expected_code": code, "mt5_server_time": clock,
            "day": "2023-01-06"}


class P003FinalVerdictTests(unittest.TestCase):
    def test_raw_bytes_must_equal_frozen_original(self):
        with self.assertRaisesRegex(ValueError, "RAW_SHA_MISMATCH"):
            gate._original_rows(b"forged csv", {})

    def test_tampered_primary_report_sha_rejected(self):
        with TemporaryDirectory() as root:
            path = Path(root) / gate.FAMILIES["BLS"]["file"]
            path.write_text('{"schema":"not the original"}')
            with self.assertRaisesRegex(ValueError, "BLS_REPORT_SHA_MISMATCH"):
                gate._source_report(Path(root), "BLS")

    def test_missing_official_mt5_identity_fails_closed(self):
        contract = {"BLS": dict(gate.FAMILIES["BLS"], match_count=1)}
        with patch.object(gate, "FAMILIES", contract):
            with self.assertRaisesRegex(ValueError, "VALUE_ID_NOT_IN_ORIGINAL"):
                gate._matched_proofs({"1": _row(1)}, {"BLS": [_bls_anchor(2)]})

    def test_mismatched_event_code_or_clock_cannot_receive_official_proof(self):
        contract = {"BLS": dict(gate.FAMILIES["BLS"], match_count=1)}
        with patch.object(gate, "FAMILIES", contract):
            with self.assertRaisesRegex(ValueError, "RAW_EVENT_IDENTITY_MISMATCH"):
                gate._matched_proofs({"1": _row(1, code="adp-nonfarm-employment-change")},
                                     {"BLS": [_bls_anchor(1)]})
            with self.assertRaisesRegex(ValueError, "RAW_EVENT_IDENTITY_MISMATCH"):
                gate._matched_proofs({"1": _row(1)},
                                     {"BLS": [_bls_anchor(1, clock="2023.01.06 13:30:00")]})

    def test_one_value_id_cannot_belong_to_two_source_families(self):
        contracts = {
            "BLS": dict(gate.FAMILIES["BLS"], match_count=1),
            "FOMC": dict(gate.FAMILIES["FOMC"], match_count=1,
                         matched_status="FOMC_SOURCE_CORROBORATED_CLOCK"),
        }
        other = dict(_bls_anchor(1), mt5_event_code="nonfarm-payrolls",
                     status="FOMC_SOURCE_CORROBORATED_CLOCK")
        with patch.object(gate, "FAMILIES", contracts):
            with self.assertRaisesRegex(ValueError, "SAME_MT5_VALUE_ASSIGNED_TO_TWO_SOURCES"):
                gate._matched_proofs({"1": _row(1)}, {"BLS": [_bls_anchor(1)], "FOMC": [other]})

    def test_all_467_distinct_proofs_are_source_specific_not_general(self):
        contract = {"BLS": dict(gate.FAMILIES["BLS"], match_count=467)}
        source = {str(i): _row(i) for i in range(1, 468)}
        rows = [_bls_anchor(i) for i in range(1, 468)]
        with patch.object(gate, "FAMILIES", contract):
            matched, outcomes = gate._matched_proofs(source, {"BLS": rows})
        self.assertEqual(len(matched), 467)
        self.assertFalse(outcomes["BLS"]["authorizes_unlisted_event_codes"])
        self.assertFalse(outcomes["BLS"]["actual_release_instant_certified_for_all"])

    def test_counts_must_not_shrink_or_promote_unknown_high_impact_events(self):
        source = {}
        proven = {}
        ident = 0
        for currency, high_count, covered in (("USD", 1935, 207),
                                              ("EUR", 555, 154)):
            for n in range(high_count):
                ident += 1
                # 27 high-impact EUR "summit" rows are all-day time mode 1.
                mode = "1" if currency == "EUR" and n >= high_count - 27 else "0"
                source[str(ident)] = _row(ident, currency=currency, mode=mode)
                if n < covered:
                    proven[str(ident)] = "BLS" if currency == "USD" else "ECB"
        for _ in range(2102):
            ident += 1
            source[str(ident)] = _row(ident, currency="EUR", impact="1", mode="3")
        result = gate._summarize(source, proven)
        self.assertEqual(result["high_impact_events_total"], 2490)
        self.assertEqual(result["high_impact_source_matched"], 361)
        self.assertEqual(result["high_impact_not_officially_matched"], 2129)
        self.assertEqual(result["all_impact_nonexact_time_mode_count"], 2129)
        self.assertEqual(result["high_impact_nonexact_time_mode_count"], 27)
        self.assertEqual(len(result["unmatched_high_impact_original_event_ids"]), 2129)
        source[str(1)]["importance_code"] = "1"
        with self.assertRaisesRegex(ValueError, "EXPECTED_FROZEN_COVERAGE_CHANGED"):
            gate._summarize(source, proven)


if __name__ == "__main__":
    unittest.main()
