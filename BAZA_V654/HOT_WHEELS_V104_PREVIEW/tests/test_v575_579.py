import unittest
from jarvis_hw.ambiguity_v575 import assess
from jarvis_hw.scene_v579 import review_report,scan
from test_v505_509 import img

def c(name,score,**kw): return dict(variant=name,combined=score,reviewed=True,**kw)
class VariantReview(unittest.TestCase):
    def test_normalization(self):
        self.assertIn('label_collision',assess({'candidates':[c('Ａ  Car',.9),c('a car',.7)]})['variant_review_issues'])
    def test_tie(self):
        self.assertEqual(assess({'candidates':[c('a',1),c('b',1)]})['variant_review_issues'],['close_scores','saturated_scores'])
    def test_invalid(self):
        for v in [True,float('nan'),float('inf'),-1,2]: self.assertIn('invalid_score',assess({'candidates':[c('a',v)]})['variant_review_issues'])
    def test_colour(self):
        self.assertIn('colour_conflict',assess({'candidates':[c('a',.9,colour_penalty=.07),c('b',.7)]})['variant_review_issues'])
    def test_order(self):
        self.assertIn('invalid_order',assess({'candidates':[c('a',.6),c('b',.9)]})['variant_review_issues'])
    def test_preserve(self):
        r={'review_state':'unbound_reference','confirmed':True,'candidates':[c('a',.9)]}; out=review_report({'rows':[r],'deferred':[r]}); self.assertEqual(out['rows'][0]['review_state'],'unbound_reference'); self.assertFalse(out['rows'][0]['confirmed']); self.assertTrue(r['confirmed']); self.assertEqual(out['variant_diagnostics']['issue_counts']['insufficient_comparison'],2)
    def test_clear(self):
        r=assess({'candidates':[c('a',.9),c('b',.7)]}); self.assertEqual(r['variant_review_issues'],[]); self.assertFalse(r['confirmed'])
    def test_scan(self):
        r=scan(img(),[]); self.assertFalse(r['valuation_allowed']); self.assertFalse(r['variant_diagnostics']['calibrated'])
    def test_margin(self):
        with self.assertRaises(ValueError): review_report({},float('nan'))
