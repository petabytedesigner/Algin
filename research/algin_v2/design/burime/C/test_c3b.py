import unittest,json,csv
from pathlib import Path
from calendar_contract import window,utc,known_windows
P=Path(__file__).resolve().parent
def readl(n):return [json.loads(x) for x in (P/n).read_text().splitlines()]
class C3b(unittest.TestCase):
    def test_population_partition(self):
        prior={e['value_id'] for e in readl('C3_asof_overlay.jsonl') if e['verified']}
        new={e['value_id'] for e in readl('C3b_new_overlay.jsonl') if e['verified']}
        self.assertFalse(prior & new)
        self.assertEqual(len(prior|new),978)
        with (P/'C3b_remaining.csv').open() as f:r=list(csv.DictReader(f))
        self.assertEqual(len(r),1512)
        self.assertFalse({e['value_id'] for e in r}&(prior|new))
    def test_advance_not_clearance(self):
        for e in readl('C3b_new_overlay.jsonl'):
            self.assertFalse(e['strict_permitted'])
            self.assertFalse(e['revision_history_complete'])
            self.assertIsNone(e['actual_utc_certified'])
            self.assertLessEqual(utc(e['known_at_utc']),window(e['scheduled_utc'])[0])
            if e['verified']:self.assertIn(e['scheduled_utc'],e['reference_clocks_utc'])
    def test_conflicts_fail_closed(self):
        new={e['value_id']:e for e in readl('C3b_new_overlay.jsonl')}
        for id in ('237158','237225'):
            e=new[id];self.assertFalse(e['verified'])
            self.assertEqual(known_windows([e],window(e['scheduled_utc'])[0]),([], [id]))
        ext=json.loads((P/'C3b_external_release_gaps.json').read_text())[-1]
        self.assertIsNone(ext['value_id']);self.assertIsNone(ext['event_id'])
        self.assertEqual(set(ext['conflicting_value_ids']),{'274275','274278'})
    def test_merged_half_open(self):
        with (P/'C3b_published_plan_windows.csv').open() as f:r=list(csv.DictReader(f))
        self.assertEqual(len(r),451)
        self.assertEqual(sum(int(x['minutes']) for x in r),9485)
        for a,b in zip(r,r[1:]):self.assertLess(utc(a['end_exclusive_utc']),utc(b['start_inclusive_utc']))
if __name__=='__main__':unittest.main()
