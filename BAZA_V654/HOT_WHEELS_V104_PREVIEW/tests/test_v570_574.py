import unittest,random
from PIL import Image
from jarvis_hw import vector_v545 as v
from jarvis_hw.fast_v471 import shifts,fit
from jarvis_hw.workspace_v570 import scope,active
from jarvis_hw.scene_v574 import scan
from test_v505_509 import img
class WorkspaceTests(unittest.TestCase):
    @unittest.skipIf(v.np is None,'NumPy missing')
    def test_exact(self):
        r=random.Random(574)
        with scope() as s:
            for i in range(30):
                q=Image.frombytes('L',(32,12),r.randbytes(384)); ref=Image.frombytes('L',(32,12),r.randbytes(384)); rows=shifts(ref)
                self.assertEqual(v.fit(q,v.prepare(rows)),fit(q,rows))
            self.assertEqual(s['vector_calls'],30)
    @unittest.skipIf(v.np is None,'NumPy missing')
    def test_memory(self):
        q=Image.new('L',(32,12),255); b=v.prepare(shifts(q)); original=b.pixels.copy()
        with scope() as s:
            v.fit(q,b);v.fit(q,b)
            self.assertEqual(s['workspace_peak_bytes'],b.pixels.nbytes+416+len(b.metadata)*8)
            self.assertEqual(s['workspace_total_bytes'],2*s['workspace_peak_bytes'])
        self.assertTrue(v.np.array_equal(original,b.pixels))
    def test_isolation(self):
        with scope() as a:
            with scope() as b: self.assertIs(active(),b)
            self.assertIs(active(),a)
        self.assertIsNone(active())
    def test_scan(self):
        r=scan(img(),[]);self.assertFalse(r['confirmed']);self.assertFalse(r['valuation_allowed']);self.assertEqual(r['workspace_diagnostics']['vector_calls'],0)
    @unittest.skipIf(v.np is None,'NumPy missing')
    def test_extremes(self):
        q=Image.new('L',(32,12),0); rows=shifts(Image.new('L',(32,12),255)); b=v.prepare(rows)
        with scope(): self.assertEqual(v.fit(q,b),fit(q,rows))
