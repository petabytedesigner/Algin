import unittest
from datetime import timedelta
from mt5_calendar_harmonize import comparison, family_map, timing_policy, utc

class HarmonizeTests(unittest.TestCase):
    def row(self, **kw):
        return dict(dict(value_id='1',event_id='840220014',event_code='10-year-note-auction',event_name='10-Year Note Auction',source_currency='USD',server_time='2023.01.11 20:00:00',importance_code='3',time_mode_code='0',reference_utc=None,reference_kind='UNKNOWN_UNMATCHED',historical_news_filter_permitted=False),**kw)
    def ff(self, **kw):
        return dict(dict(event_id=101,family_id=519,event_name='10-y Bond Auction',currency='USD',country='US',local_date='2023-01-11',utc_time='2023-01-11T18:00:00Z',time_status='REPORTED_CLOCK',page_sha256='a'*64),**kw)
    def run_match(self,rows,ff,prior=None):
        return comparison(rows,ff,prior or {},{'840220014':(519,)})
    def test_exact(self):
        out,report,_=self.run_match([self.row()],[self.ff()]); r=out[0]
        self.assertEqual(r['normalized_utc_candidate'],'2023-01-11T18:00:00Z')
        self.assertEqual(r['normalization_status'],'NEW_FF_CLOCK_CANDIDATE')
        self.assertEqual(r['modeled_block_start_utc'],'2023-01-11T17:30:00Z')
        self.assertFalse(r['historical_news_filter_permitted']); self.assertFalse(report['backtest_permitted'])
    def test_near_offset_does_not_round_source_clock(self):
        out,_,_=self.run_match([self.row()],[self.ff(utc_time='2023-01-11T18:01:00Z')]); r=out[0]
        self.assertEqual(r['normalized_utc_candidate'],'2023-01-11T18:01:00Z')
        self.assertEqual(r['normalization_status'],'NEW_FF_CLOCK_CANDIDATE_NEAR_OFFSET')
        self.assertEqual(r['retrospective_timing_policy'],'MODELED_OFFSET_UNCERTAINTY')
    def test_unmatched_no_fabricated_timestamp(self):
        out,_,_=self.run_match([self.row()],[]); r=out[0]
        self.assertIsNone(r['normalized_utc_candidate']); self.assertEqual(r['modeled_block_end_utc'],'2023-01-11T20:30:00Z')
    def test_clock_outlier(self):
        out,_,_=self.run_match([self.row()],[self.ff(utc_time='2023-01-11T10:00:00Z')]); r=out[0]
        self.assertIsNone(r['normalized_utc_candidate']); self.assertEqual(r['modeled_block_start_utc'],'2023-01-11T09:30:00Z')
    def test_prior_conflict_not_overwritten(self):
        r=self.row(reference_utc='2023-01-11T18:00:00Z',reference_kind='DIRECT_BLS_REFERENCE')
        out,_,d=self.run_match([r],[self.ff(utc_time='2023-01-11T18:02:00Z')]); self.assertEqual(len(d),1)
        self.assertEqual(out[0]['normalized_utc_candidate'],r['reference_utc']);self.assertEqual(out[0]['normalization_status'],'PRIOR_REFERENCE_CONFLICT')
        self.assertTrue(all(out[0][k]==v for k,v in r.items()))
    def test_previous_patch(self):
        p={'reference_utc':'2023-01-11T18:00:00Z','historical_news_filter_permitted':False};out,_,_=self.run_match([self.row()],[self.ff()],{'1':p})
        self.assertEqual(out[0]['prior_ff_candidate'],p);self.assertEqual(out[0]['normalization_status'],'PRIOR_FF_CANDIDATE_AGREES')
    def test_duplicate_mt5(self):
        out,_,_=self.run_match([self.row(),self.row(value_id='2')],[self.ff()]); self.assertTrue(all(r['normalization_status']=='AMBIGUOUS_MT5_DAY' for r in out))
    def test_duplicate_ff(self):
        out,_,_=self.run_match([self.row()],[self.ff(),self.ff(event_id=102)]);self.assertEqual(out[0]['normalization_status'],'AMBIGUOUS_FF_DAY')
    def test_masked(self):
        out,_,_=self.run_match([self.row()],[self.ff(utc_time='',time_status='MASKED')]);self.assertIsNone(out[0]['normalized_utc_candidate'])
    def test_all_day(self):
        out,_,_=self.run_match([self.row(time_mode_code='1')],[self.ff()]);r=out[0]
        self.assertEqual(r['retrospective_timing_policy'],'NONEXACT_MODELED_FULL_DAY');self.assertIsNone(r['normalized_utc_candidate']);self.assertEqual(utc(r['modeled_block_end_utc'])-utc(r['modeled_block_start_utc']),timedelta(hours=27))
    def test_country_mapping_fail(self):
        with self.assertRaises(ValueError):family_map([self.row()],[self.ff(country='GE')])
    def test_lower_impact(self):
        out,_,_=self.run_match([self.row(importance_code='2')],[self.ff()]);self.assertIsNone(out[0]['modeled_block_start_utc'])
    def test_midnight(self):
        r=self.row(server_time='2023.01.12 00:15:00');f=self.ff(utc_time='2023-01-11T22:15:00Z')
        out,_,_=self.run_match([r],[f]);self.assertEqual(out[0]['normalized_utc_candidate'],f['utc_time'])
    def test_known_conflict(self):
        r=self.row(event_id='840200001',server_time='2023.11.08 17:30:00');f=self.ff(family_id=10,local_date='2023-11-08',utc_time='2023-11-08T15:30:00Z')
        out,_,_=comparison([r],[f],{}, {'840200001':(10,)})
        self.assertEqual(out[0]['normalization_status'],'KNOWN_SOURCE_CONFLICT');self.assertIsNone(out[0]['normalized_utc_candidate'])

if __name__=='__main__':unittest.main()
