import unittest
from unittest.mock import patch, MagicMock
from datetime import datetime, timezone
from analytics import historical_candidate_price_paths as paths
from analytics.historical_calendar import HistoricalCalendar, utc

class CalendarIntegrationTests(unittest.TestCase):
    def test_gate_precedes_path_and_preserves_baseline(self):
        stamp = "2024-01-03T10:30:00Z"
        candidate = {"setup_id":"abc","decision_utc":stamp,"direction":"LONG","grade":"A"}
        bars = [{"time":f"2024-01-02T{i//4:02d}:{(i%4)*15:02d}:00Z"} for i in range(50)] + [{"time":stamp}]
        calendar = HistoricalCalendar.__new__(HistoricalCalendar)
        calendar.scenario = "reference"
        calendar.intervals = ((utc("2024-01-03T10:20:00Z"),utc("2024-01-03T10:40:00Z"),"1"),)
        calendar.uncertain = ()
        report = {"candidate_decisions":1,"source_run_id":"fixture","monthly_archive_sha256":"fixture"}
        with patch.object(paths,"inspect_signals",return_value=report), patch.object(paths,"MONTHS",["fixture"]), patch.object(paths.Path,"read_bytes",return_value=__import__("json").dumps({"candidate_details":[candidate]}).encode()), patch.object(paths,"parse_oanda_candles",return_value=bars), patch.object(paths,"validate_candles",return_value=bars), patch.object(paths,"ATREngine") as engine, patch.object(paths,"trace_path",return_value={"status":"TEST_PATH"}) as trace:
            engine.return_value.atr.return_value=0.001
            blocked=paths.analyze({"candles":bars},".",calendar=calendar)
            trace.assert_not_called()
            self.assertEqual(blocked["outcomes"][0]["scenarios"]["0"]["status"],"NO_ENTRY_MODELED_NEWS_BLOCK")
            self.assertEqual(blocked["outcomes"][0]["historical_news"]["event_ids"],["1"])
            calendar.intervals=()
            clear=paths.analyze({"candles":bars},".",calendar=calendar)
            self.assertEqual(trace.call_count,3)
            self.assertEqual(clear["outcomes"][0]["historical_news"]["status"],"NO_MODELED_BLOCK")
            baseline=paths.analyze({"candles":bars},".")
            self.assertEqual(trace.call_count,6)
            self.assertNotIn("historical_news", baseline["outcomes"][0])
            self.assertFalse(clear["realistic_net_pnl_calculated"])

if __name__ == "__main__": unittest.main()
