import unittest
from jarvis_hw.colour_detail_v640 import histogram,compare,assess,summarize
from jarvis_hw.scene_v644 import scan
from test_v505_509 import img
class ChromaticTests(unittest.TestCase):
    def setUp(self):
        self.red=histogram([(220,20,20)]*12,(100,100,100)); self.blue=histogram([(20,20,220)]*12,(100,100,100))
    def test_brightness(self): self.assertEqual(self.red,histogram([(110,10,10)]*12,(50,50,50)))
    def test_neutral(self): self.assertIsNone(histogram([(220,220,220)]*12,(100,100,100)))
    def test_same(self): self.assertAlmostEqual(compare(self.red,self.red),1)
    def test_distinct(self): self.assertEqual(compare(self.red,self.blue),0)
    def test_invalid(self): self.assertIsNone(compare([True]*12,self.red))
    def test_conflict(self):
        row=dict(candidates=[dict(sha256='a',reviewed=True),dict(sha256='b',reviewed=True)],confirmed=True)
        r=assess(row,self.red,{'a':self.blue,'b':self.red}); self.assertIn('chromatic_rank_conflict',r['chromatic_issues']); self.assertEqual(r['candidates'],row['candidates']); self.assertFalse(r['confirmed']); self.assertFalse(r['valuation_allowed']); self.assertEqual(summarize([r])['total'],1)
    def test_unavailable(self): self.assertIn('chromatic_evidence_unavailable',assess(dict(candidates=[dict(sha256='a',reviewed=True),dict(sha256='b',reviewed=True)]),None,{})['chromatic_issues'])
    def test_scan(self): self.assertIn('chromatic_diagnostics',scan(img(),[]))
