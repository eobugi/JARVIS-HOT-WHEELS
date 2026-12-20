import unittest,io
from PIL import Image,ImageDraw
from test_v505_509 import img,ref
from jarvis_hw.reference_quality_v585 import measure,catalog,flags,annotate
from jarvis_hw.scene_v589 import quality_report,scan

class ReferenceQuality(unittest.TestCase):
    def test_flat(self): self.assertIn('reference_low_contrast',flags(measure(img())))
    def test_exposure(self): self.assertIn('reference_extreme_exposure',flags(measure(img('white'))))
    def test_unknown(self): self.assertEqual(flags(None),['reference_quality_unknown'])
    def test_detail(self):
        im=Image.new('RGB',(80,40),'black'); ImageDraw.Draw(im).rectangle((10,10,60,30),fill='white'); b=io.BytesIO(); im.save(b,'PNG'); self.assertGreater(measure(b.getvalue())['contrast'],.1)
    def test_duplicate(self): self.assertEqual(len(catalog([ref(),ref()])[1]),1)
    def test_digest(self):
        with self.assertRaises(ValueError): catalog([dict(ref(),sha256='x')])
    def test_review_distinct(self):
        r=ref(); _,m=catalog([r]); e=annotate({'candidates':[r]},m)['reference_quality_evidence'][0]; self.assertIn('reference_low_contrast',e['issues']); self.assertNotIn('reference_unreviewed',e['issues'])
    def test_preserve(self):
        row={'candidates':[{'sha256':'x','combined':.9},{'sha256':'y','combined':.8}],'confirmed':True}; out=quality_report({'rows':[row],'deferred':[row]},{}); self.assertEqual(out['rows'][0]['candidates'],row['candidates']); self.assertFalse(out['rows'][0]['confirmed']); self.assertTrue(row['confirmed']); self.assertEqual(out['reference_quality_diagnostics']['issue_counts']['reference_quality_unknown'],4)
    def test_scan(self): self.assertFalse(scan(img(),[])['valuation_allowed'])
