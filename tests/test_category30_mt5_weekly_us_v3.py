import unittest
from datetime import date,time
from analytics.mt5_calendar_weekly_us_v3 import dol_clock, utc_at, eia_schedule, release_reference, reference

HEADER="TRANSMISSION OF MATERIALS IN THIS RELEASE IS EMBARGOED UNTIL 8:30 A.M. (Eastern) Wednesday, November 26, 2025 UNEMPLOYMENT INSURANCE WEEKLY CLAIMS"
SCHEDULE=b"""<html>The standard release time and day of the week will be at 10:30 a.m. eastern time on Wednesday with the following exceptions. All times are eastern.
<table><tr><td>January 16, 2026</td><td>January 22, 2026</td><td>Thursday</td><td>12:00 p.m.</td><td>Holiday</td></tr></table></html>"""
class TestWeeklyUS(unittest.TestCase):
    def test_holiday_dol(self):
        self.assertEqual(dol_clock(HEADER,date(2025,11,26)),time(8,30))
    def test_wrong_date(self):
        with self.assertRaises(ValueError): dol_clock(HEADER,date(2025,11,27))
    def test_missing_header(self):
        with self.assertRaises(ValueError): dol_clock("UNEMPLOYMENT INSURANCE WEEKLY CLAIMS",date(2025,11,26))
    def test_dst(self):
        self.assertEqual(utc_at(date(2026,7,2),time(8,30)).hour,12)
        self.assertEqual(utc_at(date(2026,1,8),time(8,30)).hour,13)
    def test_exception(self):
        self.assertEqual(eia_schedule(SCHEDULE)[date(2026,1,22)],time(12))
    def test_missing_date_and_delay(self):
        r={"server_time":"2023.11.08 17:30:00","time_mode_code":"0"}
        self.assertEqual(release_reference(r,set(),{},b"a",SCHEDULE,set())[1],"DATE_NOT_IN_EIA_ARCHIVE")
        self.assertEqual(release_reference(r,set(),{},b"a",SCHEDULE,{date(2023,11,8)})[1],"OFFICIAL_RELEASE_POSTPONED")
    def test_old_holiday_no_inference(self):
        r={"server_time":"2023.01.05 18:00:00","time_mode_code":"0"}
        self.assertEqual(release_reference(r,{date(2023,1,5)},{},b"a",SCHEDULE,set())[1],"HISTORICAL_EXCEPTION_CLOCK_UNPROVEN")
    def test_zero_offset_and_nonexact(self):
        at=utc_at(date(2026,7,2),time(8,30))
        r={"server_time":"2026.07.02 12:30:00","time_mode_code":"0"}
        self.assertEqual(reference(r,at,"DOL","url","hash")["observed_offset_seconds"],0)
        self.assertIsNone(reference(dict(r,time_mode_code="1"),at,"DOL","url","hash"))
