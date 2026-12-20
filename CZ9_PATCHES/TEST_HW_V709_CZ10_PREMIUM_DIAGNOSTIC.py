import tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image
import HW_V709_CZ10_PREMIUM_DIAGNOSTIC as m
class Tests(unittest.TestCase):
    def test_blank_no_invention(self):
        self.assertEqual(m.propose(Image.new('RGB',(942,911),'black')),[])
    def test_template_shape(self):
        t=m.logo_template();self.assertEqual(t.shape,(28,84));self.assertTrue(0<t.sum()<t.size)
    def synthetic(self):
        # irregular count, one missing internal anchor in second row
        return [(0.92,x,y,44,15) for y,xs in [(70,[120,230,340,450]),(190,[100,225,475]),(340,[80,220,360,500])] for x in xs]
    def test_grid_recovers_gap_without_confirmation(self):
        im=Image.new('RGB',(942,911))
        with patch.object(m,'anchors',return_value=(self.synthetic(),(942,911))):
            rows=m.propose(im)
        self.assertEqual(len(rows),12)
        self.assertEqual(sum(r['anchor_supported'] for r in rows),11)
        self.assertTrue(all(not r['geometry_verified'] for r in rows))
        self.assertTrue(all(0<=v<=1 for r in rows for pt in r['quad'] for v in pt))
    def test_isolated_row_not_counted(self):
        im=Image.new('RGB',(942,911))
        with patch.object(m,'anchors',return_value=(self.synthetic()[:4],(942,911))):
            self.assertEqual(m.propose(im),[])
    def test_crop_and_panel(self):
        im=Image.new('RGB',(942,911),'gray')
        with patch.object(m,'anchors',return_value=(self.synthetic(),(942,911))):
            rows=m.propose(im)
        with tempfile.TemporaryDirectory() as td:
            p=Path(td);files=m.crops(im,rows,p);self.assertEqual(len(files),22)
            for name in files:
                with Image.open(files[name]) as crop:self.assertGreater(crop.width,20)
            m.panel(im,rows,p);self.assertTrue((p/'review.html').exists())
            self.assertIn('Brak kotwicy',(p/'review.html').read_text())
    def test_ocr_rejects_missing_duplicate_invalid(self):
        l={'text':'BMW M5','confidence':.9,'box':[.1,.2,.4,.5]}
        raw=[dict(file='a.png',lines=[l])]
        self.assertEqual(m.validate_ocr(raw,{'a.png'}),{'a.png':[l]})
        for payload,expected in [(raw,{'b.png'}),(raw*2,{'a.png','b.png'}),([dict(file='a.png',lines=[dict(l,confidence=float('nan'))])],{'a.png'})]:
            with self.assertRaises(ValueError):m.validate_ocr(payload,expected)
    def test_catalog_ambiguity(self):
        class Index:
            def match(self,text):
                return [(dict(name=n,eligible=True,excluded=False),'literal') for n in ('A','B') if n in text]
        line=lambda t:dict(text=t,confidence=.9)
        self.assertEqual(m.candidates({'full':[line('A')]},Index())['review_hint'],'A')
        self.assertIsNone(m.candidates({'full':[line('A')],'lower':[line('B')]},Index())['review_hint'])
    def test_ocr_missing_anchor_never_cropped(self):
        with tempfile.TemporaryDirectory() as td:
            self.assertEqual(m.crops(Image.new('RGB',(100,100)),[dict(anchor_supported=False)],Path(td)),{})
if __name__=='__main__':unittest.main()
