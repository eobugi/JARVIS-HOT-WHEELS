import unittest
from unittest.mock import patch
from test_v505_509 import img,ref
from jarvis_hw.curation_v510 import prepare
from jarvis_hw.curation_v505 import prepare as old
from jarvis_hw.provenance_v490 import validate
from jarvis_hw.group_v506 import group
from jarvis_hw.audit_v511 import verify
from jarvis_hw.report_v512 import timing
from jarvis_hw.scene_v514 import scan

class CacheChecks(unittest.TestCase):
    def test_reuse(self):
        with patch('jarvis_hw.curation_v510.validate',wraps=validate) as v:
            _,a=prepare(img(),[ref(),ref(),ref()]); self.assertEqual(v.call_count,1); self.assertEqual(a['identity_reuses'],2)
    def test_bad_metadata_on_hit(self):
        for change in (dict(variant=' '),dict(parent_sha256='bad'),dict(sha256='bad')):
            with self.subTest(change=change), self.assertRaises(ValueError): prepare(img(),[ref(),dict(ref(),**change)])
    def test_conflict(self):
        rows,a=prepare(img(),[ref(),ref(name='B')]); kept,g=group(rows); self.assertEqual(kept,[]); self.assertEqual(verify(a,g)['byte_conflicts'],2)
    def test_parent(self):
        from hashlib import sha256
        q=img(); rows,a=prepare(q,[ref(),ref(parent=sha256(q).hexdigest())]); self.assertEqual(len(rows),1); self.assertEqual(a['excluded_parent'],1)
    def test_old_equivalence(self):
        q=img(); refs=[ref(),ref(),ref(img(fmt='BMP'))]; x,a=old(q,refs); y,b=prepare(q,refs); self.assertEqual(x,y); self.assertEqual(a,{k:b[k] for k in a})
    def test_no_cross_scan_cache(self):
        for _ in range(2): self.assertEqual(prepare(img(),[ref()])[1]['identity_decodes'],1)
    def test_bad_account(self):
        rows,a=prepare(img(),[ref()]); _,g=group(rows); a['identity_reuses']=2; self.assertRaises(ValueError,verify,a,g)
    def test_timing(self):
        t=timing(1,2,3); self.assertEqual(t['measured_seconds'],6); self.assertFalse(t['speedup_verified'])
    def test_empty(self):
        r=scan(img(),[]); self.assertFalse(r['confirmed']); self.assertFalse(r['valuation_allowed']); self.assertTrue(r['precuration']['identity_accounting_verified'])
    def test_leak(self):
        r=scan(img(),[ref(img(fmt='BMP'))]); self.assertEqual(r['precuration']['excluded_pixels'],1); self.assertFalse(r['confirmed'])
