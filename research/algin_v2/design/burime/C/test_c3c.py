"""Checks generated research outputs, not a live trading authorization."""
import unittest, json, csv
from pathlib import Path
from calendar_contract import window, utc, known_windows
P=Path(__file__).resolve().parent
def read(n):return json.loads((P/n).read_text())
def readl(n):return [json.loads(s) for s in (P/n).read_text().splitlines()]
class C3cTests(unittest.TestCase):
    def test_prior_overlay_preserved(self):
        a={e['value_id']:e for e in readl('C3b_combined_overlay.jsonl')}
        b={e['value_id']:e for e in readl('C3c_combined_overlay.jsonl')}
        self.assertTrue(all(b[k]==v for k,v in a.items()))
    def test_month_plans_timely_conditional(self):
        rows=readl('C3c_new_overlay.jsonl')
        self.assertEqual(len(rows),80)
        for e in rows:
            self.assertTrue(e['verified'])
            self.assertLessEqual(utc(e['known_at_utc']),window(e['scheduled_utc'])[0])
            self.assertIn(e['scheduled_utc'],e['reference_clocks_utc'])
            self.assertFalse(e['strict_permitted'])
    def test_retrospective_not_asof(self):
        claims=readl('C3c_dol_retrospective.jsonl')
        self.assertEqual(len(claims),193)
        combined={e['value_id']:e for e in readl('C3c_combined_overlay.jsonl')}
        for e in claims:
            self.assertTrue(e['clock_agreement'])
            self.assertIsNone(e['known_at_utc'])
            self.assertFalse(combined.get(e['value_id'],{}).get('verified',False))
    def test_gaps_no_synthetic_identity(self):
        gaps=read('C3c_flash_external_gaps.json')
        self.assertEqual(len(gaps),29)
        for e in gaps:
            self.assertEqual(e['ledger_matches'],0)
            self.assertIsNone(e['value_id'])
            self.assertIsNone(e['event_id'])
            self.assertIsNone(e['known_at_utc'])
            self.assertFalse(e['strict_permitted'])
    def test_partition_failclosed(self):
        s=read('C3c_summary.json')
        self.assertEqual(s['total_eligible']+s['remaining'],2490)
        self.assertEqual(s['strict_certified_minutes'],0)
        self.assertEqual(s['unknown_minutes']+s['excluded_minutes'],2016000)
        self.assertFalse(s['revision_history_complete'])
        self.assertTrue(all(not e['strict_permitted'] for e in readl('C3c_combined_overlay.jsonl')))
    def test_cancellations_no_clearance(self):
        d,e=read('C3c_cancellation_findings.json')
        self.assertEqual(len(d['dates']),7)
        self.assertEqual(e['cancelled_value_id'],'186909')
        self.assertEqual(e['existing_value_id'],'187093')
        self.assertFalse(e['strict_permitted'])
        self.assertFalse(d['strict_permitted'])
    def test_windows_union(self):
        for name,expected,n in [('C3c_published_plan_windows.csv',10720,461),('C3c_plan_plus_external_windows.csv',10765,461),('C3c_flash_retrospective_windows.csv',580,29)]:
            with (P/name).open() as f: rows=list(csv.DictReader(f))
            self.assertEqual(len(rows),n)
            self.assertEqual(sum(int(r['minutes']) for r in rows),expected)
            for a,b in zip(rows,rows[1:]):self.assertLess(utc(a['end_exclusive_utc']),utc(b['start_inclusive_utc']))
if __name__=='__main__':unittest.main()
