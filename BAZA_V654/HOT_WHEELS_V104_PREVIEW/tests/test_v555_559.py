import unittest
from unittest.mock import patch
from PIL import Image
from jarvis_hw.align_v535 import scope,shifts,fit
from jarvis_hw.fast_v471 import shifts as old_shifts,fit as old_fit
from jarvis_hw import vector_v545 as vector
from jarvis_hw.scene_v559 import scan
from test_v505_509 import img
class ThresholdTests(unittest.TestCase):
    def setUp(self): self.q=Image.new('L',(32,12),128)
    def test_bad_threshold(self):
        for n in (1,0,2.5,True):
            with self.assertRaises(ValueError):
                with scope('adaptive',promotion_after=n): pass
    @unittest.skipIf(vector.np is None,'NumPy missing')
    def test_threshold(self):
        with scope('adaptive',promotion_after=4) as s:
            b=shifts(self.q)
            for i in range(5): self.assertEqual(fit(self.q,b),old_fit(self.q,old_shifts(self.q)))
            self.assertEqual((s['pillow_fits'],s['vector_fits']),(3,2))
    @unittest.skipIf(vector.np is None,'NumPy missing')
    def test_runtime_memory(self):
        with scope('adaptive') as s:
            b=shifts(self.q);fit(self.q,b)
            with patch.object(vector,'fit',side_effect=MemoryError):
                self.assertEqual(fit(self.q,b),old_fit(self.q,old_shifts(self.q)))
            fit(self.q,b)
            self.assertEqual((s['runtime_fallbacks'],s['reserved_bytes'],s['pillow_fits'],s['vector_fits']),(1,0,3,0))
    def test_scan(self):
        r=scan(img(),[],promotion_after=3)
        self.assertFalse(r['confirmed']);self.assertFalse(r['valuation_allowed']);self.assertEqual(r['alignment_diagnostics']['promotion_after'],3)
