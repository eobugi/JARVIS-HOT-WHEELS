import unittest
from io import BytesIO
from PIL import Image
from jarvis_hw.calibration_v605 import fingerprint,audit_images,wilson,audited_trial

def picture(reverse=False,fmt='PNG'):
    im=Image.new('L',(90,80)); im.putdata([(89-x if reverse else x)*2 for y in range(80) for x in range(90)])
    b=BytesIO(); im.save(b,format=fmt); return b.getvalue()
def row(i,raw,group,truth='A'):
    return dict(id=i,source_sha256=fingerprint(raw)[0],collection_id=group,truth=truth,result=dict(candidates=[dict(variant='A',combined=.9 if truth else .1)],quality_review_ready=True))
class Audit609(unittest.TestCase):
    def setUp(self):
        self.x=picture(); self.y=picture(True); self.z=picture(fmt='BMP')
        self.a=[row('a',self.x,'cal')]; self.b=[row('b',self.y,'hold')]
    def test_hash(self): self.assertEqual(len(fingerprint(self.x)[0]),64)
    def test_near(self):
        r=audit_images(self.a,[row('b',self.z,'hold')],{'a':self.x,'b':self.z}); self.assertTrue(r['review_required'])
    def test_distinct(self): self.assertFalse(audit_images(self.a,self.b,{'a':self.x,'b':self.y})['review_required'])
    def test_mismatch(self):
        with self.assertRaises(ValueError): audit_images(self.a,self.b,{'a':self.y,'b':self.y})
    def test_distance(self):
        with self.assertRaises(ValueError): audit_images(self.a,self.b,{},distance=True)
    def test_empty_interval(self): self.assertIsNone(wilson(0,0))
    def test_small_interval(self): self.assertLess(wilson(1,1)[0],.95)
    def test_invalid_interval(self):
        with self.assertRaises(ValueError): wilson(2,1)
    def test_block_trial(self): self.assertIsNone(audited_trial(self.a,[row('b',self.z,'hold')],{'a':self.x,'b':self.z},[.8])['trial'])
    def test_trial_no_claim(self): self.assertFalse(audited_trial(self.a,self.b,{'a':self.x,'b':self.y},[.8])['calibrated'])
