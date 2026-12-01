import unittest
from analytics.mt5_calendar_utc_reference_ledger import make_candidate, build_ledger

def row(ident="1", code="unemployment-rate", eid="840030015", clock="2023.01.06 15:30:00", mode="0"):
    return dict(value_id=ident, event_id=eid, event_code=code, source_currency="USD",
                server_time=clock, time_mode_code=mode, importance_code="3")

def source():
    return dict(reference_utc="2023-01-06T13:30:00Z", source="official", source_sha256="abc",
                reference_kind="BLS_FAMILY_SCHEDULE_CANDIDATE")

class ReferenceLedgerTests(unittest.TestCase):
    def test_offset_measured_not_assumed(self):
        for h, expected in [(13, 0), (14, 3600), (15, 7200)]:
            self.assertEqual(make_candidate(row(clock=f"2023.01.06 {h}:30:00"), [source()], 1)
                             ["observed_offset_seconds"], expected)
    def test_unknown_for_unsupported_offset(self):
        self.assertIsNone(make_candidate(row(clock="2023.01.06 16:30:00"), [source()], 1))
    def test_unknown_for_nonexact_or_ambiguous(self):
        self.assertIsNone(make_candidate(row(mode="1"), [source()], 1))
        self.assertIsNone(make_candidate(row(), [source()], 2))
        self.assertIsNone(make_candidate(row(), [source(), source()], 1))
        self.assertIsNone(make_candidate(row(), [], 1))
    def test_no_wrong_code_or_missing_day_promoted(self):
        bls = [dict(time_utc="2023-01-06T13:30:00Z", title="Employment Situation for December 2022",
                    source="official", sha256="abc")]
        rows = {"1": row(), "2": row("2", code="wrong", eid="840030018"),
                "3": row("3", clock="2023.01.07 15:30:00")}
        out = build_ledger(rows, {"BEA": []}, bls, {})
        self.assertEqual(out[0]["reference_kind"], "BLS_FAMILY_SCHEDULE_CANDIDATE")
        self.assertIsNone(out[1]["reference_utc"])
        self.assertIsNone(out[2]["reference_utc"])
        self.assertFalse(any(x["historical_news_filter_permitted"] for x in out))
        self.assertEqual(out[0]["server_time"], rows["1"]["server_time"])
    def test_no_future_or_naive_clock(self):
        for value in ["2023-01-06T13:30:00", "2026-11-01T13:30:00Z"]:
            with self.assertRaises(ValueError):
                make_candidate(row(), [dict(source(), reference_utc=value)], 1)
