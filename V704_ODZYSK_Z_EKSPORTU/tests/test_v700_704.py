import unittest
import numpy as np
from jarvis_hw.card_ocr_v700 import bands
from jarvis_hw.card_ocr_v701 import panels
from jarvis_hw.card_catalog_v702 import decide,rank

class TestCardReview(unittest.TestCase):
    def setUp(self):
        self.idx={x:[{'name':x}] for x in ('audi 90 quattro','audi quattro','mercedes benz 500 e','mercedes benz 600','dino 206 gt')}
    def reads(self,*texts): return [dict(band=0,text=t) for t in texts]
    def test_blank(self): self.assertEqual(bands(np.full((100,200,3),255,np.uint8),{'label_box':[0,0,200,100]}),[])
    def test_panels(self): self.assertEqual(len(list(panels(np.zeros((12,60,3),np.uint8)))),5)
    def test_no_text(self): self.assertIsNone(decide({},[],self.idx)['suggested_name'])
    def test_duplicate(self): self.assertEqual(rank(self.reads('audi 90 quarto','audi 90 quarto'),self.idx)[0]['supporting_reads'],1)
    def test_exact(self):
        d=decide({},self.reads('dino 206 gt'),self.idx);self.assertEqual(d['suggested_name'],'dino 206 gt');self.assertFalse(d['confirmed']);self.assertFalse(d['valuation_allowed'])
    def test_fuzzy(self):
        d=decide({},self.reads('audi 90 quarto','andi 90 quatrne'),self.idx);self.assertEqual(d['suggested_name'],'audi 90 quattro');self.assertEqual(d['status'],'fuzzy_text_review')
    def test_ambiguous(self): self.assertIsNone(decide({},self.reads('mercedes benz s00'),self.idx)['suggested_name'])
    def test_conflict(self):
        self.assertEqual(decide({'catalog_candidates':[dict(exact_text=True,normalized_name='audi 90 quattro')]},self.reads('dino 206 gt'),self.idx)['status'],'conflicting_text')
