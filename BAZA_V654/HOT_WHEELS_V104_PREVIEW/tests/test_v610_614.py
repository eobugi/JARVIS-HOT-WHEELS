import unittest, random
from hashlib import sha256
from io import BytesIO
from PIL import Image
from jarvis_hw.calibration_v610 import signatures,audit_transforms,transformed_trial

def encode(im,fmt='PNG'):
    b=BytesIO(); im.save(b,format=fmt); return b.getvalue()
def row(i,raw,group):
    return dict(id=i,source_sha256=sha256(raw).hexdigest(),collection_id=group,truth='A',result=dict(candidates=[dict(variant='A',combined=.9)],quality_review_ready=True))
class Transform614(unittest.TestCase):
    def setUp(self):
        self.im=Image.new('L',(100,100)); r=random.Random(610); self.im.putdata([r.randrange(256) for _ in range(10000)])
        self.raw=encode(self.im)
    def audit(self,other,**kw):
        return audit_transforms([row('a',self.raw,'cal')],[row('b',other,'hold')],{'a':self.raw,'b':other},**kw)
    def test_signatures(self): self.assertEqual(len(signatures(self.raw)[1]),12)
    def test_rotation(self): self.assertTrue(self.audit(encode(self.im.rotate(90), 'BMP'),distance=0)['review_required'])
    def test_crop(self): self.assertTrue(self.audit(encode(self.im.crop((10,10,90,90))),distance=0)['review_required'])
    def test_unrelated(self): self.assertFalse(self.audit(encode(Image.new('L',(100,100),0)),distance=4)['review_required'])
    def test_budget(self):
        with self.assertRaises(ValueError): self.audit(encode(self.im,'BMP'),max_comparisons=143)
    def test_hash_mismatch(self):
        with self.assertRaises(ValueError): audit_transforms([row('a',self.raw,'cal')],[row('b',encode(self.im,'BMP'),'hold')],{'a':self.raw,'b':self.raw})
    def test_block(self):
        other=encode(self.im.rotate(180),'BMP'); r=transformed_trial([row('a',self.raw,'cal')],[row('b',other,'hold')],{'a':self.raw,'b':other},[.8]); self.assertIsNone(r['trial']); self.assertFalse(r['production_change'])
    def test_invalid_distance(self):
        with self.assertRaises(ValueError): self.audit(encode(self.im,'BMP'),distance=True)
