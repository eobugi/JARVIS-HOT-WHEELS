import unittest,io
from PIL import Image
from jarvis_hw.colour_v480 import describe,penalty
from jarvis_hw.variants_v481 import rerank
from jarvis_hw.review_v482 import review
from jarvis_hw.metrics_v483 import evaluate
from jarvis_hw.scene_v484 import scan
class Checks(unittest.TestCase):
    def test_gray(self):self.assertIsNone(describe(Image.new('RGB',(50,30),'gray'))['hue'])
    def test_red(self):self.assertAlmostEqual(describe(Image.new('RGB',(50,30),'red'))['hue'],0,places=4)
    def test_conflict(self):self.assertGreater(penalty({'hue':0},{'hue':120}),.06)
    def test_wrap(self):self.assertEqual(penalty({'hue':359},{'hue':1}),0)
    def test_missing(self):self.assertEqual(penalty({'hue':None},{'hue':1}),0)
    def test_rank(self):
        a=[dict(variant='A',sha256='a',combined=.9),dict(variant='B',sha256='b',combined=.86)]
        r=rerank(a,{'hue':0},{'a':{'hue':120},'b':{'hue':0}});self.assertEqual(r[0]['variant'],'B');self.assertEqual(a[0]['combined'],.9)
    def test_empty(self):self.assertEqual(rerank([],{},{}),[])
    def test_nan(self):self.assertEqual(review({'candidates':[{'combined':float('nan')} ]})['review_state'],'invalid_evidence')
    def test_conflict_gate(self):self.assertEqual(review({'candidates':[{'combined':.9,'colour_penalty':.08}]})['review_state'],'colour_conflict')
    def test_safety(self):self.assertFalse(review({'confirmed':True,'valuation_allowed':True})['confirmed'])
    def test_metrics(self):
        r=evaluate([dict(id='a',truth='X',result={'candidates':[{'variant':'X'}]}),dict(id='b',truth=None,result={'review_state':'review_required'})]);self.assertEqual((r['top1'],r['top3'],r['false_review']), (1,1,1))
    def test_no_unknown(self):self.assertIsNone(evaluate([dict(id='a',truth='X',result={})])['unknown_false_review_rate'])
    def test_duplicate(self):
        c=dict(id='a',truth=None,result={});self.assertRaises(ValueError,evaluate,[c,c])
    def test_empty_eval(self):self.assertRaises(ValueError,evaluate,[])
    def test_scan(self):
        b=io.BytesIO();Image.new('RGB',(80,80)).save(b,'PNG');r=scan(b.getvalue(),[]);self.assertEqual(r['rows'],[]);self.assertFalse(r['valuation_allowed'])
