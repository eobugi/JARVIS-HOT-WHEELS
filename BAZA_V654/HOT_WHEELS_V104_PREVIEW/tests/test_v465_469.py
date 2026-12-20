import unittest
from PIL import Image
from jarvis_hw.columns_v465 import support
from jarvis_hw.shadow_v466 import lift
from jarvis_hw.center_v467 import center
from jarvis_hw.select_v468 import select
from jarvis_hw.refine_v469 import refine,scan
from test_v440_444 import ref,car

class DenseReview(unittest.TestCase):
    def row(self,y=0,x=0):
        return dict(box=[x,y,x+100,y+40],candidates=[dict(combined=.67)],error=12,hints=['a'])
    def test_support(self):self.assertEqual(support(self.row()['box'],[self.row(40),self.row(42),self.row(80)]),2)
    def test_column(self):self.assertEqual(support(self.row()['box'],[self.row(40,100)]),0)
    def test_dark(self):
        im,changed=lift(Image.new('RGB',(20,20),(35,35,35)))
        self.assertTrue(changed)
        self.assertGreater(im.getpixel((0,0))[0],35)
    def test_bright(self):self.assertFalse(lift(Image.new('RGB',(20,20),'white'))[1])
    def test_flat(self):self.assertEqual(center(Image.new('RGB',(120,80)),[0,0,100,40]),(0,0,100,40))
    def test_edges(self):self.assertEqual(center(car(),[0,0,100,40]),(0,0,100,40))
    def test_defer(self):self.assertEqual(len(select([self.row()])[1]),1)
    def test_group(self):self.assertEqual(len(select([self.row(y) for y in (0,40,80)])[0]),3)
    def test_repeated(self):
        rows=[self.row(y) for y in (0,1,40,80)]
        a,b=select(rows)
        self.assertEqual(len(a)+len(b),4)
        self.assertEqual(b[0]['filter_reason'],'overlap')
    def test_mismatch(self):self.assertRaises(ValueError,refine,b'',[],dict(photo='bad'))
    def test_empty(self):
        report=scan(ref('a',car())['image'],[])
        self.assertEqual(report['rows'],[])
        self.assertFalse(report['valuation_allowed'])
