import unittest,io
from hashlib import sha256
from unittest.mock import patch
from PIL import Image
from jarvis_hw.cache_v485 import reference_colours
from jarvis_hw.evidence_v486 import conflicts
from jarvis_hw.gate_v487 import inspect
from jarvis_hw.eval_v488 import measure
from jarvis_hw.scene_v489 import scan

def ref(name='A'):
    b=io.BytesIO(); Image.new('RGB',(80,40),'red').save(b,'PNG'); raw=b.getvalue()
    return dict(variant=name,image=raw,sha256=sha256(raw).hexdigest(),parent_sha256='origin')
def candidate(name='A',score=.9,digest='a'):
    return dict(variant=name,combined=score,sha256=digest,reviewed=True)
class Checks(unittest.TestCase):
    def test_cache(self):
        with patch('jarvis_hw.cache_v485.describe',return_value={}) as f:
            self.assertEqual(len(reference_colours([ref(),ref()])),1); self.assertEqual(f.call_count,1)
    def test_digest(self): self.assertRaises(ValueError,reference_colours,[dict(ref(),sha256='bad')])
    def test_conflict(self): self.assertEqual(conflicts([ref(),ref('B')]),{ref()['sha256']})
    def test_same(self): self.assertFalse(conflicts([ref(),ref(' a ')]))
    def test_empty_name(self): self.assertRaises(ValueError,conflicts,[ref(' ')])
    def test_bad_score(self): self.assertEqual(inspect({'candidates':[candidate(score=float('nan'))]})['review_state'],'invalid_evidence')
    def test_order(self): self.assertEqual(inspect({'candidates':[candidate(score=.6),candidate('B')]})['review_state'],'invalid_order')
    def test_duplicate(self): self.assertEqual(inspect({'candidates':[candidate(),candidate('a',.6)]})['review_state'],'invalid_variants')
    def test_reference_conflict(self): self.assertEqual(inspect({'candidates':[candidate()]},{'a'})['review_state'],'reference_conflict')
    def test_valid(self): self.assertEqual(inspect({'candidates':[candidate(),candidate('B',.7)]})['review_state'],'review_required')
    def test_safety(self): self.assertFalse(inspect({'confirmed':True,'valuation_allowed':True,'candidates':[]})['confirmed'])
    def test_metrics(self):
        row=dict(review_state='review_required',candidates=[candidate()]); r=measure([dict(id='1',truth='A',result=row),dict(id='2',truth='B',result=row),dict(id='3',truth=None,result=row)])
        self.assertEqual((r['correct_reviews'],r['wrong_reviews'],r['review_precision']),(1,2,1/3))
    def test_no_reviews(self): self.assertIsNone(measure([dict(id='a',truth='A',result={})])['review_precision'])
    def test_missing_candidate(self): self.assertRaises(ValueError,measure,[dict(id='a',truth='A',result={'review_state':'review_required'})])
    def test_empty_scan(self): self.assertFalse(scan(ref()['image'],[])['valuation_allowed'])
    def test_self_exclusion(self): self.assertEqual(scan(ref()['image'],[ref()])['rows'],[])
