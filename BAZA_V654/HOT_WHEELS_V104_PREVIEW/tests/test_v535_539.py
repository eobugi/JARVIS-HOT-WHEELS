import random
import unittest
from PIL import Image
from jarvis_hw.align_v535 import scope,shifts,fit
from jarvis_hw.fast_v471 import shifts as old_shifts,fit as old_fit
from jarvis_hw.scene_v539 import scan
from test_v505_509 import img

class AlignmentTests(unittest.TestCase):
    def test_random_equivalence(self):
        rng=random.Random(539)
        for _ in range(30):
            q,r=[Image.frombytes('L',(32,12),bytes(rng.randrange(256) for _ in range(384))) for i in range(2)]
            with scope(): self.assertEqual(fit(q,shifts(r)),old_fit(q,old_shifts(r)))
    def test_pruning(self):
        q=Image.new('L',(32,12),128)
        with scope() as s:
            self.assertEqual(fit(q,shifts(q)),old_fit(q,old_shifts(q)))
            self.assertGreater(s['pruned'],0)
            self.assertEqual(s['comparisons']+s['pruned'],70)
            self.assertEqual(s['prepared'],70)
    def test_default(self):
        q=Image.new('L',(32,12)); self.assertIsInstance(shifts(q)[0][0],Image.Image)
    def test_fallback(self):
        q=Image.new('RGB',(32,12))
        with scope() as s:
            self.assertEqual(fit(q,shifts(q)),old_fit(q,old_shifts(q))); self.assertEqual(s['fallbacks'],1)
    def test_bad_patch(self):
        with self.assertRaises(ValueError): fit(Image.new('L',(32,12)),[(b'x',0,0,0)])
    def test_bad_query(self):
        with self.assertRaises(ValueError): fit(Image.new('RGB',(32,12)),[(bytes(208),0,0,0)])
    def test_cleanup(self):
        q=Image.new('L',(32,12))
        with self.assertRaises(RuntimeError):
            with scope(): raise RuntimeError()
        self.assertIsInstance(shifts(q)[0][0],Image.Image)
    def test_integration(self):
        r=scan(img(),[]); self.assertIn('alignment_diagnostics',r); self.assertFalse(r['confirmed']); self.assertFalse(r['valuation_allowed'])
