import unittest
from PIL import Image,ImageDraw
from test_v440_444 import car,ref
from jarvis_hw import guard_v457 as old,rank_v474 as new
from jarvis_hw.fast_v471 import fit,shifts
from jarvis_hw.align_v456 import template,align
from jarvis_hw.paint_v472 import tone,distance
from jarvis_hw.badge_v473 import badge
from jarvis_hw.scene_v474 import scan

class Compare(unittest.TestCase):
    def setUp(self):
        self.refs=[dict(ref(c,car(c)),parent_sha256='origin') for c in ('red','blue','green')]
    def test_equivalent(self):
        q=car('yellow')
        a=old.search(q,old.prepare(self.refs),'query')
        b=new.search(q,new.prepare(self.refs),'query',False)
        for key in ('variant','combined','alignment','fusion','visual'):
            self.assertEqual([r[key] for r in a['candidates']],[r[key] for r in b['candidates']])
    def test_fast(self):
        q=template(car('blue'))
        r=template(car('green',stripe=True))
        self.assertEqual(fit(q,shifts(r)),align(q,r))
    def test_achromatic(self):self.assertIsNone(tone(Image.new('RGB',(90,40),'gray')))
    def test_cool(self):self.assertTrue(210<tone(Image.new('RGB',(90,40),(50,51,60)))<250)
    def test_wrap(self):self.assertEqual(distance(359,2),3)
    def test_unknown(self):self.assertIsNone(distance(10,None))
    def test_patch(self):
        im=Image.new('RGB',(48,20),'black')
        d=ImageDraw.Draw(im)
        d.rectangle((15,5,21,14),fill='orange')
        d.rectangle((22,5,28,14),fill='white')
        self.assertTrue(badge(im))
    def test_paint_not_badge(self):self.assertFalse(badge(Image.new("RGB",(48,20),"orange")))
    def test_no_patch(self):self.assertFalse(badge(car('gray')))
    def test_parent(self):self.assertEqual(new.search(car(),new.prepare(self.refs),'origin')['candidates'],[])
    def test_no_id(self):self.assertRaises(ValueError,new.search,car(),[],None)
    def test_no_confirm(self):
        r=new.search(car('yellow'),new.prepare(self.refs),'query')
        self.assertFalse(r['confirmed'] or r['valuation_allowed'])
    def test_empty(self):self.assertFalse(scan(self.refs[0]['image'],[])['rows'])
