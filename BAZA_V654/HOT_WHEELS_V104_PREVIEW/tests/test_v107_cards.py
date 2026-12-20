import unittest,io
from PIL import Image,ImageDraw
from jarvis_hw.visible_cards_v107 import propose,overlay
from jarvis_hw.workflow import digest
from jarvis_hw.evidence import FLAGS
class CardsTest(unittest.TestCase):
    def fixture(self,blank=False):
        im=Image.new('RGB',(400,240),'black');d=ImageDraw.Draw(im)
        if not blank:
            for x in (20,220):d.rectangle((x,30,x+155,118),fill='white');d.rectangle((x+40,100,x+115,105),fill='black')
        f=io.BytesIO();im.save(f,'PNG');blob=f.getvalue();r=dict(source_sha256=digest(blob),width=400,height=240,rows=[dict(id=str(i),box=[(x+40)/400,100/240,(x+115)/400,106/240]) for i,x in enumerate((20,220))],**FLAGS);return blob,r
    def test_adjacent(self):
        b,r=self.fixture();a=propose(b,r);self.assertEqual(len(a['regions']),2);self.assertIsNone(a['physical_count']);self.assertFalse(a['physical_count_confirmed']);self.assertTrue(overlay(b,a).startswith(b'\x89PNG'))
    def test_blank(self):
        b,r=self.fixture(True);a=propose(b,r);self.assertEqual(len(a['regions']),0);self.assertEqual(len(a['rejected']),2)
    def test_wrong_hash(self):
        b,r=self.fixture();r['source_sha256']='a'*64
        with self.assertRaises(ValueError):propose(b,r)
    def test_duplicate_anchor(self):
        b,r=self.fixture();r['rows'][1]['box']=r['rows'][0]['box'];a=propose(b,r);self.assertFalse(a['regions']);self.assertEqual(len(a['rejected']),2)
    def test_unsafe_flag(self):
        b,r=self.fixture();r['physical_count_confirmed']=True
        with self.assertRaises(ValueError):propose(b,r)
