"""Boundary tests for the read-only diagnostics, not strategy validation."""
import unittest
from fractions import Fraction as F
from types import SimpleNamespace
from .audit_trace import depth, depth_class, grade
from .scan_diagnostics import retest_details, ORIGINAL_RETEST

class AuditTests(unittest.TestCase):
    def test_depth_edges(self):
        for value, label in [('-1/100','NO_TOUCH'),('0','EDGE_0_30'),('3/10','EDGE_0_30'),
                             ('30001/100000','DEEP_30_50'),('1/2','DEEP_30_50'),
                             ('51/100','DEEP_50_100'),('1','DEEP_50_100'),('11/10','BEYOND_ZONE')]:
            self.assertEqual(depth_class(F(value)),label)
    def test_symmetric(self):
        s={'low':'10','high':'12','direction':'LONG'}
        self.assertEqual(depth(s,{'low':'11'}),F(1,2))
        s['direction']='SHORT'
        self.assertEqual(depth(s,{'high':'11'}),F(1,2))
    def test_grade_boundary(self):
        self.assertEqual([grade(F(x)) for x in ['3999/100','40','5999/100','60','7999/100','80']],list('DCCBBA'))
    def test_retest_observer(self):
        s=SimpleNamespace(low='10',high='12',direction='LONG')
        b={'time':'2023-01-03T00:00:00Z','complete':True,'open':'12','high':'13','low':'11','close':'13'}
        self.assertEqual(retest_details(s,b),('DEEP_30_50',True,False,False,False))
        self.assertEqual(ORIGINAL_RETEST(s,b),(False,'NO_TOUCH_OR_DEPTH',None))
if __name__=='__main__':unittest.main()
