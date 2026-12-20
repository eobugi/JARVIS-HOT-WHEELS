import unittest,random
from unittest.mock import patch
from PIL import Image
from jarvis_hw.align_v535 import scope,shifts,fit
from jarvis_hw.fast_v471 import shifts as old_shifts,fit as old_fit
from jarvis_hw import vector_v545 as vector
from jarvis_hw.scene_v554 import scan
from test_v505_509 import img
class AdaptiveTests(unittest.TestCase):
    def setUp(self): self.q=Image.new('L',(32,12),128)
    def test_single(self):
        with scope('adaptive') as s:
            b=shifts(self.q); self.assertEqual(fit(self.q,b),old_fit(self.q,old_shifts(self.q))); self.assertEqual(s['promotions'],0)
    @unittest.skipIf(vector.np is None,'NumPy missing')
    def test_reuse(self):
        r=random.Random(554)
        with scope('adaptive') as s:
            b=shifts(self.q)
            for i in range(10):
                q=Image.frombytes('L',(32,12),r.randbytes(384)); self.assertEqual(fit(q,b),old_fit(q,old_shifts(self.q)))
            self.assertEqual((s['pillow_fits'],s['vector_fits'],s['promotions']),(1,9,1))
    def test_budget(self):
        with scope('adaptive',0) as s:
            b=shifts(self.q)
            for _ in range(3): fit(self.q,b)
            self.assertEqual((s['promotion_denied'],s['pillow_fits'],s['reserved_bytes']),(1,3,0))
    def test_no_numpy(self):
        with patch.object(vector,'np',None),scope('adaptive') as s:
            b=shifts(self.q);fit(self.q,b);fit(self.q,b);self.assertEqual(s['promotion_denied'],1)
    def test_isolation(self):
        with scope('adaptive') as s: b=shifts(self.q);fit(self.q,b)
        with scope('adaptive') as t: fit(self.q,b);self.assertEqual(t['comparisons'],0)
    def test_memory_error(self):
        with patch.object(vector,'prepare',side_effect=MemoryError),scope('adaptive') as s:
            b=shifts(self.q);fit(self.q,b);self.assertEqual(fit(self.q,b),old_fit(self.q,old_shifts(self.q)));self.assertEqual(s['promotion_denied'],1)
    def test_scan(self):
        r=scan(img(),[]);self.assertFalse(r['confirmed']);self.assertFalse(r['valuation_allowed']);self.assertEqual(r['alignment_diagnostics']['backend'],'adaptive')
    def test_invalid_budget(self):
        with self.assertRaises(ValueError):
            with scope('adaptive',-1): pass
