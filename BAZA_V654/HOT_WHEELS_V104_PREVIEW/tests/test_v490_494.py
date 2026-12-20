import unittest,io
from hashlib import sha256
from PIL import Image
from jarvis_hw.provenance_v490 import validate
from jarvis_hw.dedup_v491 import curate
from jarvis_hw.binding_v492 import verify
from jarvis_hw.split_v493 import audit
from jarvis_hw.scene_v494 import scan

def ref(name='A',fmt='PNG',reviewed=True):
    b=io.BytesIO(); Image.new('RGB',(80,40),'red').save(b,fmt); raw=b.getvalue()
    return dict(variant=name,image=raw,sha256=sha256(raw).hexdigest(),parent_sha256='a'*64,reviewed=reviewed,collection='ref')
class Checks(unittest.TestCase):
    def test_pixel_identity(self): self.assertEqual(validate(ref()),validate(ref(fmt='BMP')))
    def test_bad_digest(self): self.assertRaises(ValueError,validate,dict(ref(),sha256='x'))
    def test_bad_parent(self): self.assertRaises(ValueError,validate,dict(ref(),parent_sha256='x'))
    def test_empty_variant(self): self.assertRaises(ValueError,validate,ref(' '))
    def test_dedup(self): self.assertEqual(curate([ref(),ref(fmt='BMP')],'b'*64)[1]['duplicate_references'],1)
    def test_conflict(self): self.assertEqual(curate([ref(),ref('B','BMP')],'b'*64)[0],[])
    def test_review_conservative(self): self.assertFalse(curate([ref(),ref(reviewed=False)],'b'*64)[0][0]['reviewed'])
    def test_self(self): self.assertEqual(curate([ref()],'a'*64)[1]['excluded_self'],1)
    def test_limit(self): self.assertRaises(ValueError,curate,[ref()]*65,'b'*64)
    def test_binding(self): self.assertEqual(verify({'candidates':[dict(variant='B',sha256=ref()['sha256'])]},[ref()])['review_state'],'unbound_reference')
    def test_review_binding(self): self.assertEqual(verify({'candidates':[dict(variant='A',sha256=ref()['sha256'],reviewed=True)]},[ref(reviewed=False)])['review_state'],'unbound_reference')
    def test_safety(self): self.assertFalse(verify({'confirmed':True},[])['confirmed'])
    def test_split(self): self.assertFalse(audit([ref()],[dict(collection='new',sha256='b'*64)])['independence_verified'])
    def test_split_parent(self): self.assertRaises(ValueError,audit,[ref()],[dict(collection='new',sha256='a'*64)])
    def test_split_group(self): self.assertRaises(ValueError,audit,[ref()],[dict(collection='ref',sha256='b'*64)])
    def test_scan(self): self.assertFalse(scan(ref()['image'],[ref()])['valuation_allowed'])
