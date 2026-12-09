import io,unittest,csv,pathlib
from ordinal_ticks import read_ticks,normalize
HEADER='time_msc_raw,bid,ask,flags\n'
class TestOrdinal(unittest.TestCase):
    def test_ties_and_exact_repeats(self):
        rows=list(read_ticks(io.StringIO(HEADER+'1000,1.1,1.2,134\n1000,1.2,1.3,2\n1000,1.2,1.3,2\n1001,1.3,1.4,2\n')))
        self.assertEqual([(x.time_msc_raw,x.ordinal) for x in rows],[(1000,0),(1000,1),(1000,2),(1001,0)])
        self.assertEqual([x.bid for x in rows],['1.1','1.2','1.2','1.3'])
    def test_zero_spread_retained_not_executable(self):
        self.assertFalse(next(read_ticks(io.StringIO(HEADER+'1000,1.1,1.1,2\n'))).executable_candidate)
    def test_regression(self):
        with self.assertRaises(ValueError):list(read_ticks(io.StringIO(HEADER+'2,1,2,2\n1,1,2,2\n')))
    def test_inverted(self):
        with self.assertRaises(ValueError):list(read_ticks(io.StringIO(HEADER+'1,2,1,2\n')))
    def test_bad_schema(self):
        with self.assertRaises(ValueError):list(read_ticks(io.StringIO('time_utc,bid,ask\n')))
    def test_actual_tie_pairs(self):
        p=pathlib.Path(__file__).with_name('B3_tie_examples.csv')
        with p.open() as f:
            for r in csv.DictReader(f):
                with self.subTest(month=r['month']):
                    s=HEADER+f"{r['raw_msc']},{r['bid1']},{r['ask1']},{r['flags1']}\n{r['raw_msc']},{r['bid2']},{r['ask2']},{r['flags2']}\n"
                    rows=list(read_ticks(io.StringIO(s)))
                    self.assertEqual([x.ordinal for x in rows],[0,1])
                    self.assertNotEqual((rows[0].bid,rows[0].ask),(rows[1].bid,rows[1].ask))
    def test_output(self):
        dest=io.StringIO();normalize(io.StringIO(HEADER+'1,1.00000000,1.00010000,134\n'),dest)
        self.assertEqual(dest.getvalue(),'time_msc_raw,ordinal,bid,ask,flags\n1,0,1.00000000,1.00010000,134\n')
if __name__=='__main__':unittest.main()
