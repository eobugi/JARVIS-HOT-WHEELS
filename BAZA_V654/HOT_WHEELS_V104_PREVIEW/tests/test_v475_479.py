import unittest,io
from PIL import Image,ImageDraw
from jarvis_hw.crop_v475 import alternatives
from jarvis_hw.quality_v476 import quality
from jarvis_hw.reject_v477 import gate
from jarvis_hw.independent_v478 import validate_split
from jarvis_hw.scene_v479 import scan,refine_row
class Checks(unittest.TestCase):
    def test_up(self):self.assertEqual(alternatives((0,20,40,40),(80,80)),[(0,20,40,40),(0,18,40,38),(0,15,40,35)])
    def test_edge(self):self.assertEqual(alternatives((0,0,40,40),(80,80)),[(0,0,40,40)])
    def test_bad(self):self.assertRaises(ValueError,alternatives,(0,0,0,20),(80,80))
    def test_flat(self):self.assertEqual(quality(Image.new('RGB',(80,80))),0)
    def test_texture(self):
        im=Image.new('RGB',(48,24)); d=ImageDraw.Draw(im)
        for x in range(0,48,2):d.line((x,4,x,19),fill='white')
        self.assertGreater(quality(im),.5)
    def test_empty(self):self.assertEqual(gate({})['review_state'],'unknown_or_weak')
    def test_single(self):self.assertEqual(gate({'candidates':[{'combined':.99}]})['review_state'],'insufficient_comparison')
    def test_close(self):self.assertEqual(gate({'candidates':[{'combined':.9},{'combined':.88}]})['review_state'],'ambiguous')
    def test_provisional(self):self.assertEqual(gate({'candidates':[{'combined':.9},{'combined':.7}]})['review_state'],'provisional')
    def test_safety(self):
        r=gate({'confirmed':True,'valuation_allowed':True,'candidates':[{'combined':.99,'reviewed':True},{'combined':.7}]});self.assertFalse(r['confirmed'] or r['valuation_allowed'])
    def test_split(self):self.assertEqual(validate_split(['a'],[{'collection':'b','sha256':'x'}]),1)
    def test_leak(self):self.assertRaises(ValueError,validate_split,['a'],[{'collection':'a','sha256':'x'}])
    def test_duplicate(self):self.assertRaises(ValueError,validate_split,['a'],[{'collection':'b','sha256':'x'}]*2)
    def test_scan_empty(self):
        b=io.BytesIO();Image.new('RGB',(80,80)).save(b,'PNG');r=scan(b.getvalue(),[]);self.assertEqual(r['rows'],[]);self.assertFalse(r['confirmed'])
    def test_no_move_flat(self):
        r=refine_row(Image.new('RGB',(80,80)),{'box':(0,20,40,40),'candidates':[]},[],'x');self.assertEqual(r['box'],(0,20,40,40))
    def test_move(self):
        from unittest.mock import patch
        with patch('jarvis_hw.scene_v479.quality',side_effect=[.1,.4,.4]):
            r=refine_row(Image.new('RGB',(80,80)),{'box':(0,20,40,40),'candidates':[]},[],'x',search_fn=lambda *a:{'candidates':[{'combined':.9}]})
        self.assertEqual(r['box'],(0,18,40,38))
