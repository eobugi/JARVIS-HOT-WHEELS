import json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from app import vision_local as v,research_workbench as w,photo_acceptance as pa,variant_reference as ref,sold_review90 as sold
from app.ocr_candidates90 import candidate
from app.ocr_batch95 import partition
from app.ui import Data,UI
from app.catalog import Car
from test_ebay90 import SALE,TEXTS
class Ebay95(unittest.TestCase):
 def setUp(self):
  t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);p=Path(t.name);self.d=Data(p/'db',p/'photos');self.addCleanup(self.d.close);_,self.files=pa.inputs();self.base=w.manifest(self.files)
  self.car=Car('A','Tacoma',"'20 Toyota Tacoma",'Hot Wheels','HW Hot Trucks','','','4/10','','','',(),'test','tentative');self.d.catalog.add_many([self.car])
 def rows(self,texts):
  return v.suggest(self.base[:len(texts)],[dict(file=b['file'],lines=[dict(text=t,confidence=.9)]) for b,t in zip(self.base,texts)])
 def test_mixed_script(self):
  for token in ('TOYПТА','TOYПTA','TOYΠTA','TOYTA','TOYOTA'):
   ob=candidate([f"72/250 4/10 TOYOTA MATTEL '20 {token} TACOMA 3+ AW HOT TRUCKS"]);self.assertEqual(ob['casting'],"'20 Toyota Tacoma");self.assertFalse(ob['code_candidate'])
 def test_no_unrelated_brand(self):self.assertIsNone(candidate(['TOYПТА LAND CRUISER random']))
 def test_replay(self):self.assertEqual(sum(bool(x['observation']['casting']) for x in self.rows(TEXTS)),10)
 def test_partial_ui(self):
  with patch('app.vision_local.native',return_value=self.rows([TEXTS[0],'unknown'])):
   _,msg,html=UI(self.d,'x').action('work-ocr-import',{'confirmed':['yes'],'partial':['yes'],'_upload_names':[n for n,b in self.files[:2]]},[b for n,b in self.files[:2]])
   self.assertIn('Dodano 1',msg);self.assertIn('pominięto 1',msg);self.assertIn(self.files[1][0],html);self.assertEqual(len(self.d.catalog.all()),2);self.assertFalse(self.d.stock.all())
 def test_no_partial_default(self):
  with patch('app.vision_local.native',return_value=self.rows([TEXTS[0],'unknown'])):
   UI(self.d,'x').action('work-ocr-import',{'confirmed':['yes'],'_upload_names':[n for n,b in self.files[:2]]},[b for n,b in self.files[:2]])
   self.assertEqual(len(self.d.catalog.all()),1)
 def test_incomplete_ocr(self):self.assertRaises(ValueError,partition,self.rows([TEXTS[0]]),self.files[:2])
 def test_ref_tacoma(self):self.assertEqual({r['code'] for r in ref.for_car(self.car)},{'HCT18','HCX56'});self.assertTrue(all(not r['confirmed'] for r in ref.for_car(self.car)))
 def test_ref_wrong_ordinal(self):
  from dataclasses import replace
  self.assertEqual(ref.for_car(replace(self.car,variant='7/10')),[])
 def test_ref_color(self):
  from dataclasses import replace
  self.assertEqual([r['code'] for r in ref.for_car(replace(self.car,color='blue'))],['HCT18'])
 def test_ref_landcruiser(self):self.assertEqual([r['code'] for r in ref.lookup('Toyota Land Cruiser 80',series='Then and Now')],['HKJ41'])
 def test_ref_ford(self):self.assertEqual({r['code'] for r in ref.lookup('Ford F-100',series='HW Metro')},{'HCV93','HCY61'})
 def test_region_free_ship(self):
  r=sold.review(self.car,SALE.replace('+EUR 21,08 Lieferung','Gratis Lieferung').replace('aus Vereinigte Staaten von Amerika','aus Deutschland'),'2026-12-08');self.assertEqual(r[1]['region'],'domestic');self.assertEqual(r[1]['shipping_eur'],'0.00');self.assertIsNone(r[0]['sale_price_eur'])
 def test_repeat_warning(self):
  r=sold.review(self.car,SALE+'\n'+SALE,'2026-12-08');self.assertEqual([x['possible_duplicate'] for x in r],[False,False,True,True]);self.assertTrue(all(not x['verified'] for x in r))
 def test_unknown_origin(self):
  r=sold.review(self.car,SALE.replace('aus Vereinigte Staaten von Amerika','aus Sammlung'),'2026-12-08');self.assertEqual(r[1]['region'],'unknown')
