import unittest
from test_v440_444 import ref,car,cards
from jarvis_hw.benchmark_v459 import *
from jarvis_hw.align_v456 import align,template
from jarvis_hw.light_v455 import normalize
from PIL import ImageEnhance
class Test459(unittest.TestCase):
    def setUp(self):
        self.a=dict(ref('red',car()),parent_sha256='a')
        self.b=dict(ref('green',car('green')),parent_sha256='b')
    def test_uniform(self):self.assertEqual(normalize(Image.new('RGB',(90,40),'white')).getpixel((5,5)),(255,255,255))
    def test_dark(self):
        im=ImageEnhance.Brightness(car()).enhance(.5)
        self.assertGreater(normalize(im).getpixel((0,0))[0],150)
    def test_identity(self):
        t=template(car())
        self.assertEqual(align(t,t)['score'],1)
    def test_shift(self):
        im=car()
        shifted=Image.new('RGB',im.size,'white')
        shifted.paste(im,(6,0))
        self.assertNotEqual(align(template(im),template(shifted))['dx'],0)
    def test_no_bank(self):self.assertEqual(search(car(),prepare([]),'q')['reason'],'weak')
    def test_same_photo(self):self.assertFalse(search(car('green'),prepare([self.a]),'a')['candidates'])
    def test_low_margin(self):self.assertNotEqual(search(car(),prepare([self.b]),'q')['reason'],'proposal')
    def test_wrong_ocr(self):self.assertRaises(ValueError,scan,self.a['image'],[],dict(photo_sha256='wrong'))
    def test_box(self):self.assertRaises(ValueError,scan,self.a['image'],[],boxes=[[-1,0,10,10]])
    def test_auto(self):
        r=scan(ref('card',cards(1))['image'],[self.a,self.b])
        self.assertEqual(len(r['rows']),1)
        self.assertFalse(r['rows'][0]['valuation_allowed'])
    def test_exclusion(self):self.assertRaises(ValueError,evaluate,[self.a],[self.a])
    def test_missing(self):self.assertRaises(ValueError,summarize,[],['x'],[])
    def test_absence(self):self.assertEqual(evaluate([self.a],[self.b])['absent'],1)
