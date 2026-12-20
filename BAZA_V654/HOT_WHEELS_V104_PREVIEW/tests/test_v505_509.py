import unittest, io
from hashlib import sha256
from PIL import Image
from jarvis_hw.curation_v505 import prepare
from jarvis_hw.group_v506 import group
from jarvis_hw.audit_v507 import audit
from jarvis_hw.state_v508 import seal
from jarvis_hw.scene_v509 import scan

def img(color='red', fmt='PNG'):
    b=io.BytesIO(); Image.new('RGB',(80,40),color).save(b,fmt); return b.getvalue()
def ref(raw=None, name='A', reviewed=True, parent='a'*64):
    raw=raw or img('blue'); return dict(image=raw,sha256=sha256(raw).hexdigest(),variant=name,reviewed=reviewed,parent_sha256=parent)
class Checks(unittest.TestCase):
    def test_parent(self):
        q=img(); self.assertEqual(prepare(q,[ref(parent=sha256(q).hexdigest())])[1]['excluded_parent'],1)
    def test_pixels(self): self.assertEqual(prepare(img(),[ref(img(fmt='BMP'))])[1]['excluded_pixels'],1)
    def test_keep(self): self.assertEqual(len(prepare(img(),[ref()])[0]),1)
    def test_invalid(self): self.assertRaises(ValueError,prepare,img(),[dict(ref(),sha256='x')])
    def test_duplicate(self): self.assertEqual(group([ref(),ref()])[1]['byte_duplicates'],1)
    def test_review(self): self.assertFalse(group([ref(),ref(reviewed=False)])[0][0]['reviewed'])
    def test_conflict(self): self.assertEqual(group([ref(),ref(name='B')])[1]['byte_conflicts'],2)
    def test_account(self):
        refs,pre=prepare(img(),[ref(),ref()]); _,g=group(refs); self.assertTrue(audit(pre,g)['accounting_verified'])
    def test_bad_account(self):
        _,pre=prepare(img(),[]); _,g=group([]); g['forwarded']=1; self.assertRaises(ValueError,audit,pre,g)
    def test_seal(self):
        r=seal(dict(confirmed=True,rows=[dict(confirmed=True)],deferred=[dict(valuation_allowed=True)])); self.assertFalse(r['confirmed']); self.assertFalse(r['rows'][0]['confirmed']); self.assertFalse(r['deferred'][0]['valuation_allowed'])
    def test_scan(self):
        r=scan(img(),[ref(img(fmt='BMP'))]); self.assertEqual(r['precuration']['excluded_pixels'],1); self.assertFalse(r['confirmed'])
    def test_no_mutation(self):
        a=ref(); group([a,ref(reviewed=False)]); self.assertTrue(a['reviewed'])
