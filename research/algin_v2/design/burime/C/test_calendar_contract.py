import unittest
from calendar_contract import *
class Contract(unittest.TestCase):
    def setUp(self):
        self.r=dict(value_id="a",currency="EUR",importance="HIGH",kind="scheduled",scheduled_utc="2024-01-03T10:05:00Z", known_at_utc="2024-01-03T09:00:00Z",verified=True,evidence_id="synthetic-test")
    def test_edges(self):
        w,_=known_windows([self.r],"2024-01-03T09:55:00Z")
        for hh,expected in [("09:54:59",False),("09:55:00",True),("10:14:59",True),("10:15:00",False)]:
            self.assertEqual(contains(w,"2024-01-03T"+hh+"Z"),expected)
    def test_overlap_and_touch(self):
        a=dict(self.r,value_id="b",currency="USD",scheduled_utc="2024-01-03T10:12:00Z")
        b=dict(self.r,value_id="c",scheduled_utc="2024-01-03T10:32:00Z")
        w,_=known_windows([self.r,a,b],"2024-01-03T09:55:00Z")
        self.assertEqual([(iso(x),iso(y)) for x,y in w],[("2024-01-03T09:55:00Z","2024-01-03T10:42:00Z")])
    def test_future_revision(self):
        a=dict(self.r,scheduled_utc="2024-01-03T11:00:00Z",known_at_utc="2024-01-03T10:00:00Z")
        self.assertTrue(contains(known_windows([a,self.r],"2024-01-03T09:55:00Z")[0],"2024-01-03T10:05:00Z"))
        self.assertFalse(contains(known_windows([a,self.r],"2024-01-03T10:00:00Z")[0],"2024-01-03T10:05:00Z"))
    def test_unknown(self):
        for r in [dict(self.r,kind="date_only"),dict(self.r,kind="tentative"),dict(self.r,verified=False)]:
            self.assertEqual(known_windows([r],"2024-01-03T09:55:00Z"),([],["a"]))
    def test_actual_no_lookahead(self):
        for r in [dict(self.r,kind="actual"),dict(self.r,known_at_utc=None),dict(self.r,currency="GBP")]:
            self.assertEqual(known_windows([r],"2024-01-03T09:55:00Z"),([],[]))
    def test_schedule_recorded_after_event(self):
        r=dict(self.r,known_at_utc="2024-01-03T10:06:00Z")
        self.assertEqual(known_windows([r],"2024-01-03T10:07:00Z"),([],["a"]))
    def test_cancel(self):
        r=dict(self.r,kind="cancelled",known_at_utc="2024-01-03T09:30:00Z")
        self.assertEqual(known_windows([r,self.r],"2024-01-03T09:55:00Z"),([],[]))
    def test_conflict(self):
        with self.assertRaises(ValueError):
            known_windows([self.r,dict(self.r,scheduled_utc="2024-01-03T10:06:00Z")],"2024-01-03T09:55:00Z")
    def test_midnight(self):
        self.assertEqual(tuple(map(iso,window("2024-01-03T00:05:00Z"))),("2024-01-02T23:55:00Z","2024-01-03T00:15:00Z"))
    def test_timezone(self):
        with self.assertRaises(ValueError): utc("2024-01-03T10:00:00")
        with self.assertRaises(ValueError): utc("2024-01-03T12:00:00+02:00")
if __name__=="__main__": unittest.main(verbosity=2)
