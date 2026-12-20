import unittest
from jarvis_hw.quality_review_v590 import inspect
from jarvis_hw.paired_eval_v592 import compare
from jarvis_hw.scene_v594 import quality_review_report,scan
from test_v505_509 import img

def row():
    return dict(candidates=[dict(variant='A',sha256='a',combined=.9,reviewed=True)],reference_quality_evidence=[dict(sha256='a',metrics={'contrast':.2},issues=[])])

class QualityReview(unittest.TestCase):
    def test_ready(self): self.assertTrue(inspect(row())['quality_review_ready'])
    def test_unaligned(self):
        r=row(); r['reference_quality_evidence'][0]['sha256']='b'; self.assertFalse(inspect(r)['quality_review_ready'])
    def test_conflict(self): self.assertFalse(inspect(dict(row(),pairwise_issues=['conflict']))['quality_review_ready'])
    def test_unknown(self): self.assertFalse(inspect({})['quality_review_ready'])
    def test_invalid_score(self):
        r=row(); r['candidates'][0]['combined']=float('nan'); self.assertFalse(inspect(r)['quality_review_ready'])
    def test_evaluation(self):
        cases=[dict(id='1',truth='A',result=inspect(row())),dict(id='2',truth=None,result=inspect(row())),dict(id='3',truth='A',result=inspect(dict(row(),pairwise_issues=['conflict'])))]
        out=compare(cases); self.assertEqual((out['baseline_correct'],out['ready_correct'],out['ready_wrong'],out['withheld_correct']),(2,1,1,1)); self.assertEqual(out['ready_precision'],.5)
    def test_duplicates(self):
        c=dict(id='1',truth='A',result=inspect(row()))
        with self.assertRaises(ValueError): compare([c,c])
    def test_empty(self): self.assertIsNone(compare([])['ready_precision'])
    def test_preserve(self):
        r=row(); out=quality_review_report(dict(rows=[r],deferred=[r],confirmed=True)); self.assertEqual(out['rows'][0]['candidates'],r['candidates']); self.assertFalse(out['confirmed']); self.assertFalse(out['deferred'][0]['valuation_allowed'])
    def test_scan(self): self.assertFalse(scan(img(),[])['valuation_allowed'])
