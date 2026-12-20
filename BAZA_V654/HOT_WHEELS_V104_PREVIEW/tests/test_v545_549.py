import random,unittest
from unittest.mock import patch
from PIL import Image
from jarvis_hw import vector_v545 as vector
from jarvis_hw.align_v535 import scope,shifts,fit
from jarvis_hw.fast_v471 import shifts as old_shifts,fit as old_fit
from jarvis_hw.scene_v549 import scan
from test_v505_509 import img
class VectorTests(unittest.TestCase):
    def test_random(self):
        r=random.Random(549)
        with scope('auto'):
            for _ in range(100):
                q,p=[Image.frombytes('L',(32,12),r.randbytes(384)) for i in range(2)]
                self.assertEqual(fit(q,shifts(p)),old_fit(q,old_shifts(p)))
    def test_extreme(self):
        with scope('auto'):
            for a,b in [(0,255),(255,0),(128,128),(0,0)]:
                q,p=[Image.new('L',(32,12),x) for x in (a,b)]
                self.assertEqual(fit(q,shifts(p)),old_fit(q,old_shifts(p)))
    def test_no_numpy(self):
        q=Image.new('L',(32,12),127)
        with patch.object(vector,'np',None),scope('auto') as s:
            self.assertEqual(fit(q,shifts(q)),old_fit(q,old_shifts(q)))
            self.assertFalse(s['vector_available']);self.assertEqual(s['fallbacks'],1)
    def test_rgb(self):
        q=Image.new('RGB',(32,12))
        with scope('auto'):
            self.assertEqual(fit(q,shifts(q)),old_fit(q,old_shifts(q)))
    @unittest.skipIf(vector.np is None,'NumPy missing')
    def test_readonly(self):
        q=Image.new('L',(32,12))
        with scope('auto') as s:
            bank=shifts(q);self.assertFalse(bank.pixels.flags.writeable)
            fit(q,bank);self.assertEqual(s['vector_fits'],1);self.assertEqual(s['comparisons'],70)
    def test_scan(self):
        r=scan(img(),[]);self.assertFalse(r['confirmed']);self.assertFalse(r['valuation_allowed']);self.assertEqual(r['alignment_diagnostics']['backend'],'auto')
