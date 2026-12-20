import unittest
from jarvis_hw.evidence_v580 import compare_pair,inspect
from jarvis_hw.scene_v584 import evidence_report,scan
from test_v505_509 import img

def c(h,m,r=True): return dict(hue_difference=h,badge_match=m,reviewed=r)
class Pairwise(unittest.TestCase):
    def test_colour(self): self.assertEqual(compare_pair(c(2,False),c(8,False))['colour_preference'],'first')
    def test_badge_absence(self): self.assertEqual(compare_pair(c(2,False),c(2,False))['marking_preference'],'unknown')
    def test_missing(self): self.assertEqual(compare_pair(c(float('nan'),None),c(2,True))['colour_preference'],'unknown')
    def test_conflict(self): self.assertIn('visual_evidence_conflict',inspect({'candidates':[c(2,False),c(8,True)]})['pairwise_issues'])
    def test_low_quality(self): self.assertIn('low_crop_quality',inspect({'crop_quality':.05})['pairwise_issues'])
    def test_unreviewed(self): self.assertIn('reference_review_missing',inspect({'candidates':[c(2,True),c(8,False,False)]})['pairwise_issues'])
    def test_preserve(self):
        opts=[c(2,True),c(8,False)]; row={'candidates':opts,'review_state':'unbound_reference','confirmed':True}; out=evidence_report({'rows':[row],'deferred':[row]}); self.assertEqual(out['rows'][0]['candidates'],opts); self.assertEqual(out['rows'][0]['review_state'],'unbound_reference'); self.assertFalse(out['rows'][0]['confirmed']); self.assertTrue(row['confirmed']); self.assertEqual(out['pairwise_diagnostics']['issue_counts']['crop_quality_unknown'],2)
    def test_invalid_floor(self):
        with self.assertRaises(ValueError): evidence_report({},True)
    def test_scan(self): self.assertFalse(scan(img(),[])['valuation_allowed'])
