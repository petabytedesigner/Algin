from collections import Counter
from datetime import datetime, timezone
import unittest
from analytics import mt5_calendar_forexfactory_clock as m

class ClockTests(unittest.TestCase):
    def row(self, **kw):
        return dict(dict(source_currency="USD", event_id="123", event_code="initial-jobless-claims",
                         event_name="Initial Jobless Claims", server_time="2026.01.08 15:30:00",
                         time_mode_code="0", importance_code="3", reference_utc=None,
                         reference_kind="UNKNOWN_UNMATCHED", value_id="1"), **kw)
    def test_hf_offset(self):
        data=b"DateTime,Currency,Event\n2024-07-01T16:00:00+03:30,USD,Example\n2024-07-01T00:00:00+03:30,USD,Untimed\n"
        idx,stat=m.parse_source(data,"HF")
        self.assertEqual(next(iter(idx.values()))[0].hour,12)
        self.assertEqual(next(iter(idx.values()))[0].minute,30)
        self.assertEqual(stat["placeholder_excluded"],1)
    def test_gh_gmt(self):
        data=b"date,time,currency,event\nThu Jan 8 2026,13:30,USD,Unemployment Claims\nThu Jan 8 2026,All Day,EUR,Holiday\n"
        idx,stat=m.parse_source(data,"GH")
        self.assertEqual(next(iter(idx.values()))[0].hour,13)
        self.assertEqual(stat["nonexact_excluded"],1)
    def test_alias_and_ambiguous(self):
        r=self.row()
        dt=datetime(2026,1,8,13,30,tzinfo=timezone.utc)
        key=("USD","unemployment claims",dt.date())
        g=Counter({("USD","123",dt.date()):1})
        self.assertEqual(m.find(r,{key:[dt]},g),("UNIQUE_MATCH",dt))
        self.assertEqual(m.find(r,{key:[dt,dt]},g),("AMBIGUOUS_SOURCE",None))
        self.assertEqual(m.find(self.row(time_mode_code="1"),{key:[dt]},g),("NONEXACT_MT5",None))
    def test_coverage_gap(self):
        self.assertIsNone(m.source_for(datetime(2025,4,8).date()))
    def test_prior_and_gate(self):
        rows=[]; index={}
        for i in range(1,7):
            dt=datetime(2026,1,i,13,30,tzinfo=timezone.utc)
            r=self.row(value_id=str(i),server_time=f"2026.01.{i:02d} 15:30:00")
            if i<6:
                r.update(reference_utc=m.stamp(dt),reference_kind="DIRECT_BLS_REFERENCE")
            rows.append(r)
            index[("USD","unemployment claims",dt.date())]=[dt]
        refs,report=m.compare(rows,{"GH":index},{"GH":"x"})
        self.assertEqual(len(refs),1)
        self.assertEqual(refs[0]["value_id"],"6")
        self.assertEqual(refs[0]["observed_offset_seconds"],7200)
        self.assertFalse(refs[0]["historical_news_filter_permitted"])
        self.assertEqual(report["high_impact_counts"]["prior"]["PRIOR_RETAINED_AGREEMENT"],5)
        refs,_=m.compare(rows[-1:],{"GH":index},{"GH":"x"})
        self.assertEqual(refs,[])
    def test_other_offsets_not_inferred(self):
        r=self.row()
        dt=datetime(2026,1,8,12,30,tzinfo=timezone.utc)
        refs,report=m.compare([r],{"GH":{("USD","unemployment claims",dt.date()):[dt]}},{"GH":"x"})
        self.assertFalse(refs)
        self.assertEqual(report["high_impact_counts"]["unresolved"]["CLOCK_DISAGREEMENT"],1)

if __name__=="__main__":
    unittest.main()
