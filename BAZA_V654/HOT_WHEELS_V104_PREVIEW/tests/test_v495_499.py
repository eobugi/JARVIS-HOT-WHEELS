import unittest,io
from hashlib import sha256
from PIL import Image
from jarvis_hw.budget_v495 import bounded
from jarvis_hw.colour_v480 import describe
from jarvis_hw.query_v497 import identity
from jarvis_hw.leak_v498 import exclude
from jarvis_hw.scene_v499 import scan

def raw(fmt='PNG',color='red'):
    b=io.BytesIO(); Image.new('RGB',(80,40),color).save(b,fmt); return b.getvalue()
def ref(fmt='PNG',color='red'):
    b=raw(fmt,color); return dict(image=b,sha256=sha256(b).hexdigest(),parent_sha256='a'*64,variant='A',reviewed=True)
class Checks(unittest.TestCase):
    def test_budget(self): self.assertRaises(ValueError,bounded,[ref()],1)
    def test_count(self): self.assertRaises(ValueError,bounded,[ref()]*65)
    def test_generator(self): self.assertEqual(len(bounded(iter([ref()]))),1)
    def test_empty(self): self.assertRaises(ValueError,bounded,[{'image':b''}])
    def test_colour(self): self.assertEqual(describe(Image.new('RGB',(80,40),'red'))['brightness'],255)
    def test_query_type(self): self.assertRaises(ValueError,identity,'bad')
    def test_query_empty(self): self.assertRaises(ValueError,identity,b'')
    def test_pixels(self): self.assertEqual(identity(raw()),identity(raw('BMP')))
    def test_difference(self): self.assertNotEqual(identity(raw()),identity(raw(color='blue')))
    def test_exclude(self): self.assertEqual(exclude([ref('BMP')],identity(raw())),([],1))
    def test_keep(self): self.assertEqual(exclude([ref(color='blue')],identity(raw()))[1],0)
    def test_scan(self):
        r=scan(raw(),[ref('BMP')]); self.assertEqual(r['excluded_query_pixels'],1); self.assertFalse(r['valuation_allowed']); self.assertFalse(r['confirmed'])
