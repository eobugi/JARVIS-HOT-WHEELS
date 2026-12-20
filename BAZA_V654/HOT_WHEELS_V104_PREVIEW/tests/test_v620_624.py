import unittest
from jarvis_hw.detail_v620 import compare,assess,summarize
from jarvis_hw.scene_v624 import scan
from test_v505_509 import img
class Orientation(unittest.TestCase):
    def test_reflection(self):
        a=[0]*30;b=a.copy();a[0]=8;b[9]=8
        self.assertEqual(compare(a,b)['orientation'],'reflected')
        self.assertEqual(compare(a,b)['best'],1)
    def test_invalid(self):
        for a in ([0]*30,[1]*29,[13]*30,[True]*30): self.assertIsNone(compare(a,[1]*30))
    def test_tie(self): self.assertEqual(compare([1]*30,[1]*30)['orientation'],'ambiguous')
    def row(self):
        return dict(candidates=[dict(sha256='a'),dict(sha256='b')],detail_evidence=[dict(sha256='a',reviewed=True,similarity=.4),dict(sha256='b',reviewed=True,similarity=.9)],confirmed=True)
    def test_conflict(self):
        row=self.row();r=assess(row);self.assertEqual(r['orientation_review_issues'],['rank_conflict']);self.assertEqual(r['candidates'],row['candidates']);self.assertFalse(r['confirmed'])
    def test_shared(self):
        row=self.row();row['detail_evidence'][1]['sha256']='a';self.assertIn('shared_reference',assess(row)['orientation_review_issues'])
    def test_mismatch(self):
        row=self.row();row['detail_evidence'][1]['sha256']='c';self.assertIn('reference_mismatch',assess(row)['orientation_review_issues'])
    def test_summary(self): self.assertEqual(summarize([assess(self.row())])['issue_counts'],{'rank_conflict':1})
    def test_scan(self):
        r=scan(img(),[]);self.assertFalse(r['valuation_allowed']);self.assertIn('orientation_diagnostics',r)
