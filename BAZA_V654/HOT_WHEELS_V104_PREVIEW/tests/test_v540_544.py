import random,unittest
from PIL import Image
from jarvis_hw.align_v535 import scope,shifts,fit
from jarvis_hw.fast_v471 import shifts as old_shifts,fit as old_fit
from jarvis_hw.scene_v544 import scan
from test_v505_509 import img
class NativeTests(unittest.TestCase):
    def test_random(self):
        r=random.Random(544)
        for _ in range(40):
            q,p=[Image.frombytes('L',(32,12),r.randbytes(384)) for i in range(2)]
            with scope('pillow'): self.assertEqual(fit(q,shifts(p)),old_fit(q,old_shifts(p)))
    def test_pruning(self):
        q=Image.new('L',(32,12),128)
        with scope('pillow') as s:
            self.assertEqual(fit(q,shifts(q)),old_fit(q,old_shifts(q)))
            self.assertEqual(s['comparisons']+s['pruned'],70)
            self.assertGreater(s['pruned'],0)
    def test_fallback(self):
        q=Image.new('RGB',(32,12))
        with scope('pillow') as s:
            self.assertEqual(fit(q,shifts(q)),old_fit(q,old_shifts(q)))
            self.assertEqual(s['fallbacks'],1)
    def test_nested(self):
        q=Image.new('L',(32,12))
        with scope('pillow'):
            with scope(): self.assertIsInstance(shifts(q)[0][0],bytes)
            self.assertIsInstance(shifts(q)[0][0],Image.Image)
    def test_invalid_backend(self):
        with self.assertRaises(ValueError):
            with scope('invalid'): pass
    def test_scan(self):
        r=scan(img(),[])
        self.assertEqual(r['alignment_diagnostics']['backend'],'pillow')
        self.assertFalse(r['confirmed']); self.assertFalse(r['valuation_allowed'])
