import unittest
from jarvis_hw.detail_v625 import shifted,compare_shifted,assess,summarize
from jarvis_hw.scene_v629 import scan
from test_v505_509 import img

class ShiftTests(unittest.TestCase):
    def setUp(self):
        self.a=[0]*30; self.a[14]=8; self.a[15]=4
    def test_shift(self): self.assertEqual(shifted(self.a,1,0)[15:17],[8,4])
    def test_recover(self): self.assertEqual(compare_shifted(self.a,shifted(self.a,0,1))['best'],1)
    def test_identity(self): self.assertEqual(compare_shifted(self.a,self.a)['offset'],(0,0))
    def test_invalid(self):
        self.assertIsNone(compare_shifted(self.a,[0]*30))
        with self.assertRaises(ValueError): shifted(self.a,2,0)
    def test_loss(self):
        b=self.a.copy(); b[0]=12
        self.assertLess(compare_shifted(self.a,b)['best'],1)
    def test_assess(self):
        row=dict(candidates=[dict(sha256='a',reviewed=True),dict(sha256='b',reviewed=True)],confirmed=True)
        r=assess(row,self.a,{'a':shifted(self.a,0,1),'b':self.a})
        self.assertIn('crop_sensitive',r['shift_issues']); self.assertFalse(r['confirmed']); self.assertEqual(r['candidates'],row['candidates'])
        self.assertEqual(summarize([r])['total'],1)
    def test_shared(self):
        row=dict(candidates=[dict(sha256='a',reviewed=True)]*2)
        self.assertIn('shared_reference',assess(row,self.a,{'a':self.a})['shift_issues'])
    def test_scan(self):
        r=scan(img(),[]); self.assertFalse(r['valuation_allowed']); self.assertIn('shift_diagnostics',r)
