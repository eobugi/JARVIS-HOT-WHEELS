import unittest
from jarvis_hw.detail_v630 import warp,affine_compare,assess,summarize
from jarvis_hw.scene_v634 import scan
from test_v505_509 import img

class AffineTests(unittest.TestCase):
    def setUp(self):
        self.a=[0]*30; self.a[4]=8; self.a[15]=4; self.a[26]=8
    def test_identity(self): self.assertEqual(warp(self.a),self.a)
    def test_mass(self): self.assertAlmostEqual(sum(warp(self.a,.8,.5)),sum(self.a))
    def test_clipping(self):
        a=[0]*30; a[0]=12
        self.assertLess(sum(warp(a,1.2,-.5)),12)
    def test_invalid(self):
        with self.assertRaises(ValueError): warp(self.a,2)
        self.assertIsNone(affine_compare(self.a,None))
    def test_recover(self):
        b=[round(x) for x in warp(self.a,1,.5)]
        r=affine_compare(b,self.a)
        self.assertEqual(r['best'],1); self.assertGreater(r['gain'],0)
    def test_preserve(self):
        row=dict(candidates=[dict(sha256='a',reviewed=True),dict(sha256='b',reviewed=True)],confirmed=True)
        r=assess(row,self.a,{'a':self.a,'b':self.a})
        self.assertEqual(r['candidates'],row['candidates']); self.assertFalse(r['confirmed']); self.assertIn('ambiguous_affine_markings',r['affine_issues']); self.assertEqual(summarize([r])['total'],1)
    def test_shared(self):
        row=dict(candidates=[dict(sha256='a',reviewed=True)]*2)
        self.assertIn('shared_reference',assess(row,self.a,{'a':self.a})['affine_issues'])
    def test_scan(self):
        r=scan(img(),[]); self.assertFalse(r['valuation_allowed']); self.assertIn('affine_diagnostics',r)
