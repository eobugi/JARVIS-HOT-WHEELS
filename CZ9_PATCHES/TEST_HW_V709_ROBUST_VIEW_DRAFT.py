import unittest
import numpy as np
from PIL import Image, ImageDraw, ImageEnhance
import HW_V709_ROBUST_VIEW_DRAFT as m

def car(color=(200,35,25), roof=True, decal=True):
    im=Image.new("RGB",m.SIZE,(72,72,72))
    d=ImageDraw.Draw(im)
    d.rounded_rectangle((14,19,82,36),radius=5,fill=color)
    if roof:
        d.polygon([(34,19),(43,10),(58,10),(69,19)],fill=color)
        d.polygon([(44,12),(57,12),(62,18),(39,18)],fill=(45,75,105))
    for x in (28,69):
        d.ellipse((x-7,29,x+7,43),fill=(10,10,10))
        d.ellipse((x-3,33,x+3,39),fill=(150,150,150))
    if decal: d.rectangle((43,24,54,30),fill=(245,220,40))
    return im

def changed(im,dx=0,dy=0,scale=1,angle=0):
    a,_=m.prepare(im)
    b,valid=m.transform(a,dx,dy,scale,angle)
    b[~valid]=72/255
    return Image.fromarray(np.uint8(np.clip(b,0,1)*255))

class TestRobust(unittest.TestCase):
    def setUp(self): self.car=car()
    def test_identity(self): self.assertAlmostEqual(m.compare(self.car,self.car)["score"],1.)
    def test_shift(self):
        q=changed(self.car,dx=6,dy=-6)
        a,b=m.compare(q,self.car),m.compare(q,self.car,geometry=False)
        self.assertGreater(a["score"],b["score"]+.02)
        self.assertEqual((a["dx"],a["dy"]),(6,-6))
    def test_scale(self):
        q=changed(self.car,scale=.9)
        a=m.compare(q,self.car)
        self.assertGreater(a["score"],m.compare(q,self.car,geometry=False)["score"])
        self.assertEqual(a["scale"],.9)
    def test_exposure(self):
        q=ImageEnhance.Brightness(self.car).enhance(.75)
        r=m.compare(q,self.car)
        self.assertAlmostEqual(r["exposure_gain"],.75,delta=.03)
        self.assertGreater(r["score"],.97)
    def test_glare(self):
        q=self.car.copy(); ImageDraw.Draw(q).rectangle((42,21,49,32),fill="white")
        r=m.compare(q,self.car)
        self.assertGreater(r["glare_fraction"],0)
        self.assertLess(r["score"],1)
        self.assertGreater(r["score"],.9)
    def test_large_glare_not_ignored(self):
        q=self.car.copy(); ImageDraw.Draw(q).rectangle((20,0,70,30),fill="white")
        self.assertIsNone(m.compare(q,self.car,geometry=False))
    def test_rotation(self):
        q=changed(self.car,angle=6)
        r=m.compare(q,self.car)
        self.assertGreater(r["score"],m.compare(q,self.car,geometry=False)["score"])
        self.assertEqual(r["angle"],6)
    def test_multiview(self):
        r=m.rank(self.car,"body",[m.View("A","rear","body",car(roof=False)),m.View("A","side","body",self.car),m.View("B","other","body",car((15,40,210),False,False))])
        self.assertEqual(len(r["candidates"]),2)
        self.assertEqual(r["candidates"][0]["view_id"],"side")
        self.assertEqual(r["status"],"review_candidate")
        self.assertFalse(r["identity_confirmed"])
    def test_ambiguity(self):
        r=m.rank(self.car,"body",[m.View("A","a","body",self.car),m.View("B","b","body",self.car)])
        self.assertEqual(r["status"],"ambiguous")
    def test_media(self):
        r=m.rank(self.car,"body",[m.View("A","a","package",self.car)])
        self.assertEqual(r["status"],"insufficient_evidence")
    def test_one_candidate(self):
        r=m.rank(self.car,"body",[m.View("A","a","body",self.car)])
        self.assertEqual(r["status"],"insufficient_competition")
    def test_blank(self):
        self.assertIsNone(m.compare(Image.new("RGB",m.SIZE,"white"),self.car))
    def test_invalid(self):
        with self.assertRaises(ValueError): m.prepare(Image.new("RGB",(4,4)))
        with self.assertRaises(ValueError): m.rank(self.car,"body",[],min_margin=float("nan"))
    def test_duplicate(self):
        v=m.View("A","a","body",self.car)
        with self.assertRaises(ValueError): m.rank(self.car,"body",[v,v])
    def test_coverage(self):
        a,_=m.prepare(self.car)
        _,mask=m.transform(a,50,0,1,0)
        self.assertIsNone(m.compare_pixels(a,a,mask))
    def test_independent_shift(self):
        q=Image.new("RGB",m.SIZE,(72,72,72))
        q.paste(self.car,(6,0))
        self.assertEqual(m.compare(q,self.car)["dx"],6)
        self.assertGreater(m.compare(q,self.car)["score"],m.compare(q,self.car,geometry=False)["score"])
    def test_independent_resize(self):
        q=Image.new("RGB",m.SIZE,(72,72,72))
        q.paste(self.car.resize((86,43),Image.Resampling.BILINEAR),(5,2))
        self.assertGreater(m.compare(q,self.car)["score"],m.compare(q,self.car,geometry=False)["score"])
    def test_close_variants_abstain(self):
        r=m.rank(self.car,"body",[m.View("A","a","body",self.car),m.View("B","b","body",car(decal=False))])
        self.assertEqual(r["status"],"ambiguous")
        self.assertFalse(r["identity_confirmed"])
    def test_decal_difference(self):
        self.assertLess(m.compare(self.car,car(decal=False))["score"],1.)

if __name__=="__main__": unittest.main()
