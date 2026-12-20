import unittest
from PIL import Image
from jarvis_hw.scene_v564 import planned_scope,scan
from jarvis_hw.align_v535 import shifts,fit
from jarvis_hw.fast_v471 import shifts as old_shifts,fit as old_fit
from jarvis_hw import vector_v545 as vector
from test_v505_509 import img
class PlannedTests(unittest.TestCase):
    def setUp(self): self.q=Image.new('L',(32,12),128)
    def test_skip(self):
        with planned_scope(expected_reuse=2) as s:
            b=shifts(self.q)
            for _ in range(4): self.assertEqual(fit(self.q,b),old_fit(self.q,old_shifts(self.q)))
            self.assertEqual((s['planned_skips'],s['promotions'],s['pillow_fits']),(1,0,4))
    @unittest.skipIf(vector.np is None,'NumPy missing')
    def test_promote(self):
        with planned_scope(expected_reuse=5) as s:
            b=shifts(self.q)
            for _ in range(3): self.assertEqual(fit(self.q,b),old_fit(self.q,old_shifts(self.q)))
            self.assertEqual((s['promotions'],s['vector_fits']),(1,2))
    def test_invalid(self):
        for opts in ({'expected_reuse':True},{'expected_reuse':0},{'budget_bytes':True},{'minimum_reuse':1}):
            with self.assertRaises(ValueError):
                with planned_scope(**opts): pass
    @unittest.skipIf(vector.np is None,'NumPy missing')
    def test_array(self):
        rows=old_shifts(self.q); b=vector.prepare(rows)
        self.assertEqual(b.pixels.shape,(70,208));self.assertFalse(b.pixels.flags.writeable)
        self.assertEqual(vector.fit(self.q,b),old_fit(self.q,rows))
    def test_scan(self):
        r=scan(img(),[],expected_reuse=1)
        self.assertFalse(r['confirmed']);self.assertFalse(r['valuation_allowed']);self.assertEqual(r['alignment_diagnostics']['expected_reuse'],1)
