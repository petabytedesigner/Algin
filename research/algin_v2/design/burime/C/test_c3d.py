import unittest,json,csv
from pathlib import Path
from calendar_contract import utc
P=Path(__file__).resolve().parent
def read(n):return json.loads((P/n).read_text())
def readl(n):return [json.loads(l) for l in (P/n).read_text().splitlines()]
class C3dTests(unittest.TestCase):
    def test_eia_date_partition(self):
        rows=readl('C3d_eia_date_checks.jsonl')
        self.assertEqual(len(rows),200)
        self.assertEqual(sum(r['archive_date_match'] for r in rows),197)
        self.assertEqual({r['ledger_date'] for r in rows if not r['archive_date_match']},{'2023-11-08','2025-12-24','2025-12-30'})
    def test_double_release_not_duplicate(self):
        r=next(x for x in readl('C3d_eia_date_checks.jsonl') if x['ledger_date']=='2023-11-15')
        self.assertEqual(len(r['archive_report_entries']),2)
        self.assertEqual({x['data_ending_label'] for x in r['archive_report_entries']},{'3','10'})
    def test_eia_gaps_no_remap(self):
        gaps=read('C3d_eia_external_gaps.json')
        self.assertEqual({g['date'] for g in gaps},{'2025-12-29','2025-12-31'})
        self.assertTrue(all(g['value_id'] is None and g['event_id'] is None for g in gaps))
    def test_diaries_not_identity(self):
        a=readl('C3d_ecb_diary_date_checks.jsonl')
        self.assertEqual(len(a),264)
        self.assertEqual(sum(bool(x['candidate_entries']) for x in a),100)
        self.assertTrue(all(x['known_at_utc'] is None and not x['strict_permitted'] for x in a))
    def test_programme_slot_not_actual_speech(self):
        a=read('C3d_ecb_programme_checks.json')
        self.assertEqual(len(a),18)
        self.assertEqual(len({i for x in a for i in x['matching_value_ids']}),17)
        self.assertTrue(all(x['known_at_utc'] is None and not x['strict_permitted'] for x in a))
    def test_pmi_header_no_promotion(self):
        a=readl('C3d_pmi_final_checks.jsonl')
        self.assertEqual(len(a),4)
        self.assertTrue(all(x['embargo_utc'] in x['reference_clocks_utc'] and x['known_at_utc'] is None for x in a))
    def test_flash_evidence_grades(self):
        a=read('C3d_flash_external_additional.json')
        self.assertEqual(len(a),5)
        self.assertEqual(sum(bool(x['embargo_utc']) for x in a),2)
        self.assertTrue(all(x['value_id'] is None and x['known_at_utc'] is None and not x['strict_permitted'] for x in a))
        self.assertTrue(all(x['window_start'] is None for x in a if x['embargo_utc'] is None))
        with (P/'C3d_flash_retrospective_windows.csv').open() as f: rows=list(csv.DictReader(f))
        self.assertEqual(len(rows),31)
        self.assertEqual(sum(int(x['minutes']) for x in rows),620)
        self.assertTrue(all(utc(x['start_inclusive_utc'])<utc(x['end_exclusive_utc']) for x in rows))
    def test_unchanged_asof_partition(self):
        a,b=read('C3c_summary.json'),read('C3d_summary.json')
        for k in ('total_eligible','remaining','union_intervals','union_minutes','union_plus_external_minutes','unknown_minutes','excluded_minutes','strict_certified_minutes','strict_permitted'):
            self.assertEqual(a[k],b[k])
        self.assertEqual(sum(b['remaining_by_status'].values()),1432)
        self.assertEqual(b['unknown_minutes']+b['excluded_minutes'],2016000)
        self.assertFalse(b['revision_history_complete'])
        with (P/'C3d_remaining.csv').open() as f: d={x['value_id'] for x in csv.DictReader(f)}
        self.assertEqual(d,{x['value_id'] for x in readl('C2_calendar_v1.jsonl')}-{x['value_id'] for x in readl('C3c_combined_overlay.jsonl') if x['verified']})
if __name__=='__main__':unittest.main()
