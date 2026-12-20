import unittest
from jarvis_hw.reliability_v650 import inspect, report
from jarvis_hw.scene_v654 import scan
import test_v645_649
from test_v505_509 import img

class ReliabilityTests(unittest.TestCase):
    def setUp(self):
        self.row=test_v645_649.FusionTests().row()
        self.good=dict(width=100,height=100,contrast=.3,edge_energy=.2,dark_fraction=.1,bright_fraction=.1)
        self.metrics={'a':self.good.copy(),'b':self.good.copy()}
    def diagnostic(self): return inspect(self.row,self.metrics)['reliability_diagnostics']
    def test_good(self): self.assertEqual(self.diagnostic()['status'],'agreement')
    def test_missing(self):
        del self.metrics['a']; self.assertEqual(self.diagnostic()['status'],'quality_limited')
    def test_low_detail(self):
        self.metrics['b']['edge_energy']=0; self.assertIn('reference_low_detail',self.diagnostic()['issues'])
    def test_conflict_preserved(self):
        self.row['chromatic_evidence'][0]['similarity']=0; self.metrics.clear(); self.assertEqual(self.diagnostic()['status'],'conflict')
    def test_rank_preserved(self):
        out=inspect(self.row,self.metrics); self.assertEqual(out['candidates'],self.row['candidates']); self.assertFalse(out['confirmed']); self.assertFalse(out['valuation_allowed'])
    def test_report(self):
        out=report({'rows':[self.row],'deferred':[self.row]},self.metrics); self.assertEqual(out['reliability_summary']['statuses'],{'agreement':2}); self.assertFalse(out['deferred'][0]['valuation_allowed'])
    def test_invalid_margin(self):
        with self.assertRaises(ValueError): report({}, {}, float('nan'))
    def test_scan(self): self.assertIn('reliability_summary',scan(img(),[]))
