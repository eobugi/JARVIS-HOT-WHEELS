import unittest
from jarvis_hw.fusion_v645 import inspect, report
from jarvis_hw.scene_v649 import scan
from test_v505_509 import img

class FusionTests(unittest.TestCase):
    def row(self):
        return dict(candidates=[dict(sha256=k,reviewed=True,contour=s) for k,s in [('a',.9),('b',.4)]],chromatic_evidence=[dict(sha256=k,reviewed=True,similarity=s) for k,s in [('a',.9),('b',.4)]],vertical_evidence=[dict(sha256=k,reviewed=True,comparison={'best':s}) for k,s in [('a',.9),('b',.4)]],confirmed=True,valuation_allowed=True)
    def status(self,r): return inspect(r)['fusion_diagnostics']['status']
    def test_agreement(self): self.assertEqual(self.status(self.row()),'agreement')
    def test_conflict(self):
        r=self.row(); r['chromatic_evidence'][0]['similarity']=0; self.assertEqual(self.status(r),'conflict')
    def test_missing(self):
        r=self.row(); del r['vertical_evidence']; self.assertEqual(self.status(r),'incomplete')
    def test_misaligned(self):
        r=self.row(); r['vertical_evidence'].reverse(); self.assertEqual(self.status(r),'incomplete')
    def test_unreviewed(self):
        r=self.row(); r['candidates'][0]['reviewed']=False; self.assertEqual(self.status(r),'unusable_pair')
    def test_ambiguous(self):
        r=self.row(); r['candidates'][0]['contour']=.5; self.assertEqual(self.status(r),'ambiguous')
    def test_rank_conflict(self):
        r=self.row(); r['candidates'][0]['contour']=0; r['chromatic_evidence'][0]['similarity']=0; r['vertical_evidence'][0]['comparison']['best']=0; self.assertEqual(self.status(r),'rank_conflict')
    def test_gates(self):
        r=self.row(); out=report({'rows':[r],'deferred':[r],'confirmed':True}); self.assertFalse(out['confirmed']); self.assertFalse(out['deferred'][0]['valuation_allowed']); self.assertEqual(out['rows'][0]['candidates'],r['candidates']); self.assertEqual(out['fusion_summary']['total'],2)
    def test_bad_margin(self):
        with self.assertRaises(ValueError): inspect(self.row(),float('nan'))
    def test_scan(self): self.assertIn('fusion_summary',scan(img(),[]))
