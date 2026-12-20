import unittest
from unittest.mock import patch
from test_v505_509 import img,ref
from jarvis_hw.preflight_v520 import inspect
from jarvis_hw.curation_v521 import prepare
from jarvis_hw.curation_v515 import prepare as old
from jarvis_hw.group_v516 import group
from jarvis_hw.audit_v522 import verify
from jarvis_hw.report_v523 import diagnostics
from jarvis_hw.scene_v524 import scan

class HeaderChecks(unittest.TestCase):
    def test_duplicates(self):
        _,a=inspect([ref()]*3); self.assertEqual((a['header_reads'],a['header_reuses']),(1,2))
    def test_budget(self):
        with self.assertRaises(ValueError): inspect([ref()]*2, pixel_limit=4000)
    def test_digest(self):
        with self.assertRaises(ValueError): inspect([ref(),dict(ref(),sha256='bad')])
    def test_snapshot(self):
        r=ref(); rows,_=inspect([r]); self.assertIsNot(rows[0],r)
    def test_equivalence(self):
        rows=[ref(),ref(img('blue','BMP')),ref(name='B')]; a,p=prepare(img(),rows); b,q=old(img(),rows); self.assertEqual(a,b); self.assertEqual({k:p[k] for k in q},q)
    def test_metadata(self):
        with self.assertRaises(ValueError): prepare(img(),[ref(),ref(parent='bad')])
    def test_account(self):
        pairs,a=prepare(img(),[ref(),ref()]); _,g=group(pairs); self.assertTrue(verify(a,g)['header_accounting_verified']); a['header_reuses']=0; self.assertRaises(ValueError,verify,a,g)
    def test_report(self):
        pairs,a=prepare(img(),[ref(),ref()]); _,g=group(pairs); d=diagnostics(verify(a,g)); self.assertEqual(d['header_reuses'],1); self.assertFalse(d['speedup_verified'])
    def test_integration(self):
        with patch('jarvis_hw.scene_v524.baseline',return_value={'rows':[{'confirmed':True}],'deferred':[]}) as b:
            r=scan(img(),[ref(),ref()]); self.assertEqual(len(b.call_args.args[1]),1); self.assertFalse(r['rows'][0]['confirmed']); self.assertFalse(r['valuation_allowed'])
    def test_empty(self):
        r=scan(img(),[]); self.assertEqual(r['reference_volume']['header_reads'],0); self.assertFalse(r['confirmed'])
