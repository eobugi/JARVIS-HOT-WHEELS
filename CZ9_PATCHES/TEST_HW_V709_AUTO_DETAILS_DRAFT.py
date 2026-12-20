import unittest
from PIL import Image,ImageDraw
from HW_V709_AUTO_DETAILS_DRAFT import propose,fuse,recognize

def car():
 im=Image.new('RGB',(384,192),'white'); d=ImageDraw.Draw(im); d.rectangle((35,65,345,140),fill='red'); d.polygon([(90,65),(130,35),(250,35),(290,65)],fill='blue')
 for x in (85,300):
  d.ellipse((x-25,125-25,x+25,125+25),fill='black'); d.ellipse((x-12,125-12,x+12,125+12),fill='gray')
 d.rectangle((125,75,165,94),fill='yellow'); d.rectangle((145,75,155,94),fill='black')
 return im
class TestAuto(unittest.TestCase):
 def test_geometry(self):
  p=propose(car()); self.assertEqual(p['status'],'proposed'); self.assertEqual(len(p['wheels']),2); self.assertEqual(len(p['regions']),3)
 def test_blank(self): self.assertEqual(propose(Image.new('RGB',(384,192)))['status'],'uncertain_geometry')
 def test_small(self):
  with self.assertRaises(ValueError): propose(Image.new('RGB',(20,20)))
 def test_agree(self): self.assertTrue(fuse({'status':'review_candidate','candidates':[{'variant':'A'}]},['A'])['ocr_agrees'])
 def test_conflict(self): self.assertEqual(fuse({'status':'review_candidate','candidates':[{'variant':'A'}]},['B'])['status'],'ocr_conflict')
 def test_ambiguous(self): self.assertEqual(fuse({'status':'review_candidate','candidates':[{'variant':'A'}]},['A','B'])['status'],'ocr_ambiguous')
 def test_no_override(self): self.assertEqual(fuse({'status':'ambiguous','candidates':[{'variant':'A'}]},['A'])['status'],'ambiguous')
 def test_no_confirm(self): self.assertFalse(fuse({'status':'review_candidate','candidates':[{'variant':'A'}]},['A'])['identity_confirmed'])
 def test_invalid_ocr(self):
  with self.assertRaises(ValueError): fuse({'status':'ambiguous','candidates':[]},'A')
 def test_pipeline_blank(self): self.assertEqual(recognize(Image.new('RGB',(384,192)),'body',[])['status'],'uncertain_geometry')
 def test_pipeline(self):
  from HW_V709_ROBUST_VIEW_DRAFT import View
  from PIL import ImageOps
  im=car(); result=recognize(im,'body',[View('A','a','body',im),View('B','b','body',ImageOps.invert(im))],['A'])
  self.assertEqual(result['visual']['candidates'][0]['variant'],'A'); self.assertFalse(result['identity_confirmed'])
 def test_package_rejected(self):
  with self.assertRaises(ValueError): recognize(car(),'package',[])
