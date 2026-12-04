import json
import tempfile
import unittest
import zipfile
from datetime import date, datetime, timezone
from pathlib import Path
from forexfactory_offline import parse_page, scan, pages


def make_page(mask=False, shown='2:30pm', event_id=123, second=False, different=False):
    at=int(datetime(2026,11,5,13,30,tzinfo=timezone.utc).timestamp())
    day=int(datetime(2026,11,4,23,0,tzinfo=timezone.utc).timestamp())
    event=dict(id=event_id,ebaseId=11,dateline=at,date='Nov 5, 2026',name='Example',currency='USD',country='US',impactName='high',timeLabel=shown,timeMasked=mask)
    data=[dict(dateline=day,events=[event])]
    prefix="'User Timezone': 'Europe/Belgrade';\nwindow.calendarComponentStates[1] = {days: "
    text=prefix+json.dumps(data)+'};'
    if second:
        if different: event['id']+=1
        text+='\n'+prefix+json.dumps(data)+'};'
    return text.encode()

class Tests(unittest.TestCase):
    def test_clock(self):
        rows,days,zone,n=parse_page(make_page())
        self.assertEqual(rows[0]['utc_time'],'2026-11-05T13:30:00Z')
        self.assertEqual(rows[0]['time_status'],'REPORTED_CLOCK')
        self.assertEqual(days,{'2026-11-05'})
    def test_mask(self):
        rows,*_=parse_page(make_page(mask=True,shown='All Day'))
        self.assertEqual(rows[0]['time_status'],'MASKED')
        self.assertEqual(rows[0]['utc_time'],'')
    def test_bad_clock(self):
        rows,*_=parse_page(make_page(shown='4:30pm'))
        self.assertEqual(rows[0]['time_status'],'CLOCK_CONFLICT')
        self.assertEqual(rows[0]['utc_time'],'')
    def test_repeated_state(self):
        rows,_,_,n=parse_page(make_page(second=True))
        self.assertEqual((len(rows),n),(1,2))
    def test_different_state(self):
        with self.assertRaisesRegex(ValueError,'conflicting'):
            parse_page(make_page(second=True,different=True))
    def test_missing_zone(self):
        with self.assertRaisesRegex(ValueError,'timezone'):
            parse_page(make_page().replace(b'User Timezone',b'Unknown'))
    def test_zip_and_dedup(self):
        with tempfile.TemporaryDirectory() as t:
            z=Path(t)/'test.zip'
            with zipfile.ZipFile(z,'w') as f:
                f.writestr('site/calendar/index.html',make_page())
                f.writestr('site/calendar/other.html',make_page())
                f.writestr('site/external/calendar/index.html',make_page(event_id=456))
                f.writestr('site/forum/index.html',b'not a calendar')
            rows,report,_=scan([z],date(2026,11,5),date(2026,11,7))
            self.assertEqual(len(rows),1)
            self.assertEqual(report['duplicate_observations'],1)
            self.assertEqual(report['missing_requested_local_days'],['2026-11-06'])
            self.assertFalse(report['historical_news_filter_permitted'])
    def test_conflicting_id_across_pages(self):
        with tempfile.TemporaryDirectory() as t:
            a,b=Path(t)/'a.html',Path(t)/'b.html'
            a.write_bytes(make_page()); b.write_bytes(make_page(shown='4:30pm'))
            rows,report,_=scan([a,b],date(2026,11,5),date(2026,11,6))
            self.assertEqual(rows,[]); self.assertEqual(report['conflicting_ids'],1)
    def test_out_of_window(self):
        with tempfile.TemporaryDirectory() as t:
            a=Path(t)/'a.html';a.write_bytes(make_page())
            rows,report,_=scan([a],date(2023,1,1),date(2026,11,1))
            self.assertEqual(rows,[]); self.assertEqual(report['observed_requested_local_days'],0)

if __name__=='__main__': unittest.main()
