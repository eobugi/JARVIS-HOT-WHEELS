import unittest
import numpy as np
from PIL import Image, ImageDraw, ImageEnhance
import HW_V709_LOCAL_MARKS_DRAFT as m
from HW_V709_ROBUST_VIEW_DRAFT import View

REG=[m.Region("door","mark",(.43,.48,.61,.70))]
PAINT=m.Region("paint","paint",(.18,.48,.37,.62))
SHAPE=m.Region("roof","shape",(.35,.16,.68,.39))

def car(mark="cross",paint=(190,40,25),roof=True):
    im=Image.new("RGB",m.SIZE,(72,72,72)); d=ImageDraw.Draw(im)
    d.rounded_rectangle((24,35,167,76),radius=8,fill=paint)
    if roof:
        d.polygon([(62,35),(83,17),(119,17),(139,35)],fill=paint)
        d.polygon([(85,20),(116,20),(128,34),(72,34)],fill=(45,75,105))
    for x in (55,140):
        d.ellipse((x-13,63,x+13,89),fill=(10,10,10))
        d.ellipse((x-5,71,x+5,81),fill=(150,150,150))
    if mark=="cross":
        d.rectangle((95,49,102,64),fill="yellow"); d.rectangle((87,54,110,59),fill="yellow")
    elif mark=="stripe":
        d.rectangle((87,51,110,61),fill="yellow")
    elif mark=="blue":
        d.rectangle((95,49,102,64),fill="cyan"); d.rectangle((87,54,110,59),fill="cyan")
    return im

def v(im,id="a",variant="A",media="body"): return View(variant,id,media,im)

class TestDetails(unittest.TestCase):
    def setUp(self): self.q=car()
    def test_identity(self):
        r=m.evaluate(self.q,v(self.q),REG)
        self.assertAlmostEqual(r["score"],1.)
    def test_mark_shape(self):
        a,b=m.evaluate(self.q,v(self.q),REG),m.evaluate(self.q,v(car("stripe")),REG)
        self.assertGreater(a["local_score"]-b["local_score"],.08)
        self.assertLess(a["global_score"]-b["global_score"],.03)
    def test_mark_color(self):
        r=m.evaluate(self.q,v(car("blue")),REG)
        self.assertGreater(r["local"]["door"]["color_error"],.05)
    def test_paint(self):
        a=m.evaluate(self.q,v(car(paint=(30,40,190))),[PAINT])
        self.assertGreater(a["local"]["paint"]["color_error"],.1)
    def test_shape(self):
        r=m.evaluate(self.q,v(car(roof=False)),[SHAPE])
        self.assertGreater(r["local"]["roof"]["gradient_error"],.03)
    def test_rank_near_variants(self):
        r=m.rank(self.q,"body",[v(car("stripe"),"b","B"),v(self.q)],REG)
        self.assertEqual(r["status"],"review_candidate")
        self.assertEqual(r["candidates"][0]["variant"],"A")
        self.assertFalse(r["identity_confirmed"])
    def test_identical_variants(self):
        self.assertEqual(m.rank(self.q,"body",[v(self.q),v(self.q,"b","B")],REG)["status"],"ambiguous")
    def test_one_candidate(self):
        self.assertEqual(m.rank(self.q,"body",[v(self.q)],REG)["status"],"insufficient_competition")
    def test_wrong_medium(self):
        self.assertEqual(m.rank(self.q,"body",[v(self.q,media="package")],REG)["status"],"insufficient_evidence")
    def test_missing_rival(self):
        blank=Image.new("RGB",m.SIZE,"white")
        r=m.rank(self.q,"body",[v(self.q),v(blank,"b","B")],REG)
        self.assertEqual(r["status"],"insufficient_evidence")
        self.assertEqual(r["incomplete_variants"],["B"])
    def test_occlusion(self):
        mask=np.zeros((96,192),bool); mask[46:68,82:118]=True
        self.assertIsNone(m.evaluate(self.q,v(self.q),REG,mask)["local_score"])
    def test_glare(self):
        q=self.q.copy();ImageDraw.Draw(q).rectangle((82,46,117,67),fill="white")
        self.assertIsNone(m.evaluate(q,v(self.q),REG)["local_score"])
    def test_flat_mark(self):
        q=car("none")
        self.assertIsNone(m.evaluate(q,v(self.q),REG)["local_score"])
    def test_flat_paint_ok(self):
        self.assertIsNotNone(m.evaluate(self.q,v(self.q),[PAINT])["local_score"])
    def test_resolution(self):
        q=self.q.resize((64,32))
        self.assertIsNone(m.evaluate(q,v(self.q),REG)["local_score"])
    def test_exposure(self):
        q=ImageEnhance.Brightness(self.q).enhance(.8)
        self.assertGreater(m.evaluate(q,v(self.q),REG)["local_score"],.96)
    def test_shift(self):
        q=Image.new("RGB",m.SIZE,(72,72,72));q.paste(self.q,(12,0))
        shifted=[m.Region("door","mark",(.43+12/192,.48,.61+12/192,.70))]
        self.assertGreater(m.evaluate(q,v(self.q),shifted)["local_score"],.95)
    def test_conflicting_marks_and_paint(self):
        r=m.rank(self.q,"body",[v(car("stripe")),v(car("cross",paint=(190,110,25)),"b","B")],REG+[PAINT])
        self.assertEqual(r["status"],"conflicting_details")
        self.assertIn("door",r["conflicts"])
        self.assertFalse(r["identity_confirmed"])
    def test_combined_shift_exposure(self):
        q=Image.new("RGB",m.SIZE,(72,72,72));q.paste(self.q,(12,0))
        q=ImageEnhance.Brightness(q).enhance(.8)
        shifted=[m.Region("door","mark",(.43+12/192,.48,.61+12/192,.70))]
        self.assertGreater(m.evaluate(q,v(self.q),shifted)["local_score"],.93)
    def test_multiview(self):
        r=m.rank(self.q,"body",[v(car("stripe"),"a1"),v(self.q,"a2"),v(car("blue"),"b","B")],REG)
        self.assertEqual(r["candidates"][0]["view_id"],"a2")
        self.assertEqual(len(r["candidates"]),2)
    def test_region_validation(self):
        for regions in [[],[m.Region("x","mark",(0,0,.01,.01))],REG+REG,REG+[m.Region("overlap","paint",(.5,.5,.7,.7))]]:
            with self.subTest(regions=regions), self.assertRaises(ValueError): m.region_bounds(regions)
    def test_bad_mask(self):
        with self.assertRaises(ValueError):m.evaluate(self.q,v(self.q),REG,np.zeros((3,3),bool))
    def test_duplicate(self):
        with self.assertRaises(ValueError):m.rank(self.q,"body",[v(self.q),v(self.q)],REG)

if __name__=="__main__":unittest.main()
