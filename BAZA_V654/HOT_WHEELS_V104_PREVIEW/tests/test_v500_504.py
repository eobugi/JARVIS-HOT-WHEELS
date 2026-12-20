import unittest,io
from hashlib import sha256
from PIL import Image
from jarvis_hw.resources_v500 import preflight
from jarvis_hw.timing_v501 import measured
from jarvis_hw.parent_v502 import exclude_parent
from jarvis_hw.report_v503 import diagnostics
from jarvis_hw.scene_v504 import scan

def raw(color='red'):
    b=io.BytesIO(); Image.new('RGB',(80,40),color).save(b,'PNG'); return b.getvalue()
def ref(color='red',parent='a'*64):
    b=raw(color); return dict(image=b,sha256=sha256(b).hexdigest(),parent_sha256=parent,variant='A',reviewed=True)
class Checks(unittest.TestCase):
    def test_pixels(self): self.assertEqual(preflight([ref(),ref()])[1],6400)
    def test_limit(self): self.assertRaises(ValueError,preflight,[ref(),ref()],6399)
    def test_boundary(self): self.assertEqual(preflight([ref()],3200)[1],3200)
    def test_empty(self): self.assertEqual(preflight([]),([],0))
    def test_generator(self): self.assertEqual(preflight(iter([ref()]))[1],3200)
    def test_timing(self):
        value,t=measured(sum,[1,2]); self.assertEqual(value,3); self.assertGreaterEqual(t,0)
    def test_parent(self): self.assertEqual(exclude_parent(raw(),[ref(parent=sha256(raw()).hexdigest())]),([],1))
    def test_keep(self): self.assertEqual(exclude_parent(raw(),[ref()])[1],0)
    def test_report(self):
        r=diagnostics(dict(confirmed=True,valuation_allowed=True),3,1,0,0); self.assertFalse(r['confirmed']); self.assertFalse(r['valuation_allowed']); self.assertFalse(r['resource_diagnostics']['benchmark_verified'])
    def test_scan(self):
        r=scan(raw(),[ref(parent=sha256(raw()).hexdigest())]); self.assertEqual(r['resource_diagnostics']['excluded_query_parent'],1); self.assertFalse(r['confirmed'])
    def test_invalid_query(self): self.assertRaises(ValueError,scan,b'',[])
