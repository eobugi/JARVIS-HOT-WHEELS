import unittest
from PIL import Image
from jarvis_hw.scene_v564 import planned_scope
from jarvis_hw.reuse_v565 import scope,copy_bank
from jarvis_hw.bank_v525 import scope as bank_scope,prepare
from jarvis_hw.align_v535 import shifts,fit
from jarvis_hw.fast_v471 import shifts as old_shifts,fit as old_fit
from jarvis_hw.scene_v569 import scan
from jarvis_hw import vector_v545 as vector
from test_v505_509 import img
class ReuseTests(unittest.TestCase):
    def setUp(self): self.q=Image.new('L',(32,12),128)
    def test_copy(self):
        with planned_scope() as state,scope(state):
            b=shifts(self.q); rows=[({'a':[]},b,None,None)]; c=copy_bank(rows)
            self.assertIs(c[0][1],b); self.assertIsNot(c[0][0],rows[0][0]); self.assertEqual(state['shared_bank_copies'],1)
    def test_scope_isolation(self):
        with planned_scope() as state:
            b=shifts(self.q)
        with planned_scope() as other,scope(other): self.assertIsNot(copy_bank([(None,b,None,None)])[0][1],b)
    @unittest.skipIf(vector.np is None,'NumPy missing')
    def test_reuse(self):
        with planned_scope(promotion_after=3) as s,scope(s),bank_scope():
            def build(_): return [(None,shifts(self.q),None,None)]
            for i in range(3):
                b=prepare(build,[])[0][1]; self.assertEqual(fit(self.q,b),old_fit(self.q,old_shifts(self.q)))
            self.assertEqual((s['pillow_fits'],s['vector_fits'],s['promotions']),(2,1,1))
    def test_no_scope(self):
        with planned_scope():
            b=shifts(self.q); self.assertIsNot(copy_bank([(None,b,None,None)])[0][1],b)
    def test_scan(self):
        r=scan(img(),[]); d=r['alignment_diagnostics']; self.assertEqual(d['reuse_policy'],'observed'); self.assertEqual(d['promotion_after'],3); self.assertEqual(d['observed_fits'],0); self.assertFalse(r['confirmed']);self.assertFalse(r['valuation_allowed']);self.assertGreaterEqual(d['elapsed_seconds'],0)
    def test_declared(self):
        d=scan(img(),[],expected_reuse=1)['alignment_diagnostics'];self.assertEqual(d['reuse_policy'],'declared')
