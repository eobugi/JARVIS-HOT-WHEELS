import unittest
from jarvis_hw.detail_v635 import transform,compare,assess,summarize
from jarvis_hw.scene_v639 import scan
from test_v505_509 import img

class VerticalTests(unittest.TestCase):
    def setUp(self):
        self.a=[0]*30; self.a[14]=8; self.a[16]=8
    def test_identity(self): self.assertEqual(transform(self.a),self.a)
    def test_mass(self): self.assertAlmostEqual(sum(transform(self.a,.8,1,.5)),16)
    def test_clipping(self):
        a=[0]*30; a[4]=8
        self.assertEqual(sum(transform(a,1,1,-.5)),4)
    def test_invalid(self):
        with self.assertRaises(ValueError): transform(self.a,1,2)
        self.assertIsNone(compare(None,self.a))
    def test_vertical_recovery(self):
        b=[int(x) for x in transform(self.a,1,1,.5)]
        r=compare(b,self.a)
        self.assertEqual(r['best'],1); self.assertGreater(r['gain'],0)
    def test_preserve(self):
        row=dict(candidates=[dict(sha256='a',reviewed=True),dict(sha256='b',reviewed=True)],confirmed=True)
        r=assess(row,self.a,{'a':self.a,'b':self.a})
        self.assertEqual(r['candidates'],row['candidates']); self.assertFalse(r['confirmed']); self.assertFalse(r['valuation_allowed']); self.assertIn('ambiguous_vertical_markings',r['vertical_issues']); self.assertEqual(summarize([r])['total'],1)
    def test_shared(self):
        self.assertIn('shared_reference',assess(dict(candidates=[dict(sha256='a',reviewed=True)]*2),self.a,{'a':self.a})['vertical_issues'])
    def test_scan(self):
        r=scan(img(),[]); self.assertFalse(r['valuation_allowed']); self.assertIn('vertical_diagnostics',r)
