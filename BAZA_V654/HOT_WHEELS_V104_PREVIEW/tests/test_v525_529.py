import unittest
from unittest.mock import patch
from test_v505_509 import img,ref
from jarvis_hw.bank_v525 import scope,prepare
from jarvis_hw.rank_v474 import prepare as actual
from jarvis_hw.scene_v529 import scan

def row(**kw):
    return dict(ref(),source='local test',**kw)

class BankTests(unittest.TestCase):
    def test_reuse(self):
        with scope() as s:
            self.assertEqual(prepare(lambda r:[1],[row()]),[1]); self.assertEqual(prepare(lambda r:[2],[row()]),[1]); self.assertEqual((s['builds'],s['reuses']),(1,1))
    def test_no_scope(self):
        self.assertEqual(prepare(lambda r:[1],[row()]),[1]); self.assertEqual(prepare(lambda r:[2],[row()]),[2])
    def test_metadata(self):
        with scope() as s:
            prepare(lambda r:[],[row()]); prepare(lambda r:[],[dict(row(),reviewed=False)]); self.assertEqual(s['builds'],2)
    def test_source(self):
        with scope() as s:
            prepare(lambda r:[],[row()]); prepare(lambda r:[],[dict(row(),source='other')]); self.assertEqual(s['builds'],2)
    def test_parent(self):
        with scope() as s:
            prepare(lambda r:[],[row()]); prepare(lambda r:[],[dict(row(),parent_sha256='b'*64)]); self.assertEqual(s['builds'],2)
    def test_invalid_digest(self):
        with scope():
            prepare(lambda r:[],[row()]); self.assertRaises(ValueError,prepare,lambda r:[],[dict(row(),image=b'bad')])
    def test_mutation(self):
        with scope():
            b=prepare(lambda r:[[]],[row()]); b[0].append(1); c=prepare(lambda r:None,[row()]); self.assertEqual(c,[[]]); c[0].append(2); self.assertEqual(prepare(lambda r:None,[row()]),[[]])
    def test_exception_cleanup(self):
        with self.assertRaises(RuntimeError):
            with scope() as s:
                prepare(lambda r:[],[row()]); raise RuntimeError()
        self.assertIsNone(s['bank']); self.assertEqual(prepare(lambda r:[2],[row()]),[2])
    def test_actual_empty(self):
        with scope() as s:
            self.assertEqual(actual([]),[]); self.assertEqual(actual([]),[]); self.assertEqual((s['builds'],s['reuses']),(1,1))
    def test_integration(self):
        result=scan(img(),[]); self.assertEqual(result['bank_diagnostics']['requests'],2); self.assertEqual(result['bank_diagnostics']['reuses'],1); self.assertFalse(result['confirmed']); self.assertFalse(result['valuation_allowed'])
    def test_independent_scans(self):
        a=scan(img(),[]); b=scan(img(),[]); self.assertEqual(a['bank_diagnostics']['builds'],1); self.assertEqual(b['bank_diagnostics']['builds'],1)
    def test_nonempty_equivalence(self):
        from PIL import Image,ImageDraw
        from io import BytesIO
        from jarvis_hw.scene_v524 import scan as old
        im=Image.new('RGB',(96,40),'white'); d=ImageDraw.Draw(im)
        d.rectangle((12,12,84,29),fill='blue'); d.ellipse((18,24,32,37),fill='black'); d.ellipse((65,24,79,37),fill='black')
        b=BytesIO(); im.save(b,'PNG'); r=dict(ref(b.getvalue()),source='synthetic')
        expected=old(img(),[r]); result=scan(img(),[r]); self.assertEqual(result['bank_diagnostics']['reuses'],1)
        for k in ('rows','deferred','confirmed','valuation_allowed','reference_volume'):
            self.assertEqual(result[k],expected[k])
