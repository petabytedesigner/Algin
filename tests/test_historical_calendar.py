import unittest
from datetime import datetime, timezone
from analytics.historical_calendar import HistoricalCalendar, utc, annotate_candidates

class HistoricalCalendarTests(unittest.TestCase):
    def setUp(self):
        self.c = HistoricalCalendar.__new__(HistoricalCalendar)
        self.c.scenario = "reference"
        self.c.intervals = ((utc("2024-01-03T10:20:00Z"), utc("2024-01-03T10:40:00Z"), "1"),)
        self.c.uncertain = ((utc("2024-01-03T12:00:00Z"), utc("2024-01-03T13:00:00Z"), "2"),)

    def check(self, time):
        return self.c.evaluate_entry("2024-01-03T"+time+"Z", instrument="EUR_USD")

    def test_inclusive_boundaries(self):
        for time in ("10:20:00", "10:30:00", "10:40:00"):
            self.assertEqual(self.check(time)["status"], "MODELED_NEWS_BLOCK")
        for time in ("10:19:59", "10:40:01"):
            self.assertTrue(self.check(time)["hypothetical_entry_allowed"])

    def test_uncertain_is_blocked(self):
        self.assertFalse(self.check("12:30:00")["hypothetical_entry_allowed"])
        self.assertEqual(self.check("12:30:00")["status"], "MODELED_TIMING_UNKNOWN")

    def test_never_certifies(self):
        self.assertFalse(self.check("09:00:00")["historical_news_filter_permitted"])

    def test_outside_scope(self):
        for instrument, time in (("USD_JPY","2024-01-03T10:00:00Z"), ("EUR_USD","2027-01-01T00:00:00Z")):
            self.assertEqual(self.c.evaluate_entry(time, instrument=instrument)["status"], "OUTSIDE_RESEARCH_SCOPE")

    def test_non_utc_rejected(self):
        for time in ("2024-01-03T10:00:00", "2024-01-03T10:00:00+02:00"):
            with self.assertRaises(ValueError): utc(time)

    def test_annotation_preserves_signal(self):
        source = [{"setup_id":"abc", "decision_utc":"2024-01-03T10:30:00Z"}]
        annotated = annotate_candidates(self.c, source)
        self.assertEqual(annotated[0]["setup_id"], "abc")
        self.assertNotIn("historical_news", source[0])
        self.assertFalse(annotated[0]["historical_news"]["hypothetical_entry_allowed"])

if __name__ == "__main__":
    unittest.main()
