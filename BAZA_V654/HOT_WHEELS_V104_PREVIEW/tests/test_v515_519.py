import unittest
from unittest.mock import patch
from test_v505_509 import img,ref
from jarvis_hw.curation_v515 import prepare
from jarvis_hw.group_v516 import group
from jarvis_hw.audit_v517 import verify
from jarvis_hw.report_v518 import volume
from jarvis_hw.scene_v519 import scan
from jarvis_hw.curation_v510 import prepare as old
from jarvis_hw.dedup_v491 import curate
from hashlib import sha256

class PixelGrouping(unittest.TestCase):
    def run_group(self,refs):
        pairs,a=prepare(img(),refs); rows,g=group(pairs); return rows,verify(a,g)
    def test_formats(self):
        rows,a=self.run_group([ref(),ref(img('blue','BMP'))]); self.assertEqual(len(rows),1); self.assertEqual(a['pixel_duplicates'],1)
    def test_conflict(self):
        rows,a=self.run_group([ref(),ref(img('blue','BMP'),name='B')]); self.assertEqual(rows,[]); self.assertEqual(a['pixel_conflicts'],2)
    def test_review(self):
        rows,a=self.run_group([ref(),ref(img('blue','BMP'),reviewed=False)]); self.assertFalse(rows[0]['reviewed'])
    def test_bad_metadata(self):
        with self.assertRaises(ValueError): prepare(img(),[ref(),dict(ref(),sha256='bad')])
    def test_parent(self):
        rows,a=self.run_group([ref(parent=sha256(img()).hexdigest()),ref()]); self.assertEqual(a['excluded_parent'],1)
    def test_query(self):
        rows,a=self.run_group([ref(img(fmt='BMP'))]); self.assertEqual(a['excluded_pixels'],1)
    def test_equivalence(self):
        refs=[ref(),ref(img('blue','BMP')),ref(img('green'),name='C')]; rows,a=self.run_group(refs); prior,_=old(img(),refs); expected,_=curate(prior,sha256(img()).hexdigest()); self.assertEqual(rows,expected)
    def test_account(self):
        pairs,a=prepare(img(),[ref()]); _,g=group(pairs); g['forwarded']=0; self.assertRaises(ValueError,verify,a,g)
    def test_volume(self):
        _,a=self.run_group([ref(),ref(img('blue','BMP'))]); self.assertEqual(volume(a)['removed_by_pixel_grouping'],1)
    def test_forward(self):
        with patch('jarvis_hw.scene_v519.baseline',return_value={'rows':[{'confirmed':True}],'deferred':[]}) as b:
            r=scan(img(),[ref(),ref(img('blue','BMP'))]); self.assertEqual(len(b.call_args.args[1]),1); self.assertFalse(r['rows'][0]['confirmed']); self.assertFalse(r['valuation_allowed'])
    def test_empty(self):
        r=scan(img(),[]); self.assertFalse(r['confirmed']); self.assertEqual(r['reference_volume']['forwarded_references'],0)
