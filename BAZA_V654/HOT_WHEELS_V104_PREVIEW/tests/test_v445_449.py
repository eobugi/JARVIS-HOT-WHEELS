from test_v440_444 import car,cards,ref
from jarvis_hw.desk_v449 import build,prepare,compare,filter_words,straighten
from jarvis_hw import contour_v447 as shape,markings_v448 as marks
import unittest
from PIL import Image,ImageDraw

class New(unittest.TestCase):
    def test_angles(self):
        for a in [-16,0,12]:
            with self.subTest(a=a):
                _,angle=straighten(cards(1).rotate(a))
                self.assertLessEqual(abs(angle+a),2)
    def test_blank(self):self.assertEqual(straighten(car())[1],0)
    def test_clean(self):
        words=[dict(confidence=.9,text=t) for t in ['Hot Wheels','Ford Focus','ford focus','®','A12','<script>']]
        self.assertEqual(filter_words(words)[0],'Ford Focus A12')
    def test_bad(self):
        for v in [float('nan'),True,.3,1.1,None]:
            self.assertFalse(filter_words([dict(confidence=v,text='Ford')])[0])
    def test_outline(self):
        a=shape.outline(car())
        b=car()
        ImageDraw.Draw(b).rectangle((10,5,80,22),fill='red')
        self.assertGreater(shape.similarity(a,a),shape.similarity(a,shape.outline(b)))
    def test_no_shape(self):self.assertIsNone(shape.outline(car('white')))
    def test_stripe(self):
        a=marks.signature(car(stripe=True))
        self.assertIsNotNone(a)
        self.assertEqual(marks.similarity(a,a),1)
    def test_no_pattern(self):self.assertIsNone(marks.similarity(None,None))
    def test_vertical(self):
        a=car()
        ImageDraw.Draw(a).rectangle((43,6,54,30),fill='yellow')
        self.assertLess(marks.similarity(marks.signature(a),marks.signature(car(stripe=True))),.7)
    def test_duplicate(self):
        a=ref('a',car())
        self.assertRaises(ValueError,prepare,[a,a],'x')
    def test_views(self):
        refs=prepare([ref('red',car()),ref('Red',car(stripe=True)),ref('green',car('green'))],'x')
        r=compare(car(),refs,'green')
        self.assertEqual(r['candidates'][0]['views'],2)
        self.assertEqual(r['candidates'][0]['variant'],'red')
        self.assertEqual(r['state'],'proposal')
        self.assertFalse(r['valuation_allowed'])
    def test_ambiguous(self):
        refs=prepare([ref('red',car()),ref('other',car('#fe0000'))],'x')
        self.assertEqual(compare(car(),refs,'red')['state'],'uncertain')
    def test_panel(self):
        a=ref('photo',cards(1))
        d=dict(photo_sha256=a['sha256'],rows=[dict(observations=[dict(box=[.3,.3,.4,.4],text='Ford Focus',confidence=.92)])])
        r,p=build(a['image'],d,[])
        self.assertIn('Ford Focus',p)
        self.assertFalse(r['rows'][0]['confirmed'])
