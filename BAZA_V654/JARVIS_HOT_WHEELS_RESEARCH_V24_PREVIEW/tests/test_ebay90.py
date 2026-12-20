import json, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlsplit, parse_qs
from app import vision_local as v,research_workbench as w, sold_review90 as sold, variant_reference as ref, photo_acceptance as pa
from app.ui import Data,UI
from app.catalog import Car
ROOT=Path(__file__).resolve().parents[1]/'examples'/'real_photos'
# Transcribed from the user's real M1 screen. No new native OCR performed on Linux.
TEXTS=["CHEVROLET CA CHEVROLET ISKY RACING CAMS C/G 3+ '55 CHEVY BEL AIR GASSER WURKSHOP 241/250","hotwheels.com TONCRS TURBO GRecicu 3+ NISSAN SKYLINE RS (KDR30) M41FR 1/10 NIGHTBURNERZ","SHOWDOWN SCAN & RACE GUARANTEED FOR LIFE FALKET YILIN 3+ TOYOTA SUPRA HW WORKSHOP","1/10 3+ CUSTOM '70 HONDA N600 MATTE KW J-IMPORTS","204/250 3/10 THEN I.NOW MATTELE TOYOTA LAND CRUISER 80 3+ H.L","7/10 3+ TOYOTA LAND CRUISER 80 MH","72/250 4/10 TOYOTA MATTEL '20 TOYПTA TACOMA 3+ AW HOT TRUCKS","MOCNEYES HOT WHEELS LBooY SHOPJ El Sogundo CA MATTEL '56 FORD F-100 76/250 8/10 3+ HW METRO","hotwheels.com XV8WN 1/10 3+ 73 FORD FALCON XB HW FLAME","MATTEL TOYOTA SUPRA 232/250 8/10 90 3+ HW: THE '90S"]
NAMES=["'55 Chevy Bel Air Gasser",'Nissan Skyline RS (KDR30)','Toyota Supra',"Custom '70 Honda N600",'Toyota Land Cruiser 80','Toyota Land Cruiser 80',"'20 Toyota Tacoma","'56 Ford F-100","'73 Ford Falcon XB",'Toyota Supra']
# Transcriptions of two actual sale cards; no item ID, no independent verification.
SALE="""Verkauft 14. Okt 2026
Hot Wheels '55 Chevy Bel Air Gasser Blau HW Workshop 2014 OVP
Neu (Sonstige) | Privat
EUR 6,00
Preisvorschlag akzeptiert
+EUR 6,19 Lieferung
Verkauft 21. Nov 2026
Hot Wheels 55 CHEVY BEL AIR GASSER 2014 HW Performance ISKY Cams #241 blau
Neu | Privat
EUR 9,88
Sofort-Kaufen
+EUR 21,08 Lieferung
aus Vereinigte Staaten von Amerika"""
class Ebay90(unittest.TestCase):
 def setUp(self):
  self.t=tempfile.TemporaryDirectory();self.addCleanup(self.t.cleanup);p=Path(self.t.name);self.d=Data(p/'db',p/'photos');self.addCleanup(self.d.close);self.exp,self.files=pa.inputs();self.base=w.manifest(self.files)
  self.car=Car('A','Chevy',"'55 Chevy Bel Air Gasser",'Hot Wheels','HW Workshop','2014','BFF17','1/10 Isky','blue','sealed','new',(),'test','confirmed');self.d.catalog.add_many([self.car])
 def suggest(self,texts,base=None):
  b=self.base[:len(texts)] if base is None else base;return v.suggest(b,[dict(file=r['file'],lines=[dict(text=l,confidence=.9) for l in ([t] if isinstance(t,str) else t)]) for r,t in zip(b,texts)])
 def test_replay_second_batch(self):
  r=self.suggest(TEXTS);self.assertEqual([x['observation']['casting'] for x in r],NAMES);self.assertTrue(all(not x['observation']['code_candidate'] and not x['observation']['color'] for x in r))
 def test_m1_two_fixes(self):
  r=self.suggest(['180/250 1/5 84 ALDI SPORT QHATTRO 3+ RALLY CHAMPS',"RYUS RIDES '91 MAZDA MX-5 MIATA 119/250 4/10 3+ HWJ-IMPORTS"]);self.assertEqual([x['observation']['casting'] for x in r],[self.exp[7]['casting'],self.exp[9]['casting']])
 def test_generic_isolated_name(self):
  r=self.suggest([['Porsche 911 GT3','HW Turbo','2/5']])[0]['observation'];self.assertEqual(r['casting'],'Porsche 911 GT3');self.assertEqual(r['code_candidate'],'')
 def test_ambiguity(self):self.assertEqual(self.suggest(['Toyota Supra Toyota Land Cruiser 80'])[0]['observation']['casting'],'')
 def test_sponsor_not_name(self):self.assertEqual(self.suggest(['Ford Racing Club'])[0]['observation']['casting'],'')
 def test_short_sponsor(self):
  q=w.queries(self.car.casting,self.car.series,'blue','Isky Racing Cams, C/G','BFF17','2014');self.assertEqual(q[0]['query'],'Hot Wheels Chevy Bel Air Gasser Isky');self.assertIn('Hot Wheels BFF17',[x['query'] for x in q]);self.assertIn('LH_PrefLoc',parse_qs(urlsplit(q[0]['sold']).query));self.assertNotIn('LH_PrefLoc',parse_qs(urlsplit(q[0]['international_sold']).query))
 def test_rare_variants(self):self.assertEqual({x['code'] for x in ref.lookup('Chevy Bel Air Gasser')},{'BFF17','BFF38'})
 def test_import_one_step(self):
  with patch('app.vision_local.native',return_value=self.suggest(TEXTS)):
   _,msg,_=UI(self.d,'x').action('work-ocr-import',{'confirmed':['yes'],'_upload_names':[n for n,b in self.files]},[b for n,b in self.files]);self.assertIn('Dodano 10',msg);self.assertEqual(len(self.d.catalog.all()),11);self.assertTrue(all(x.confidence=='tentative' for x in self.d.catalog.all() if x.sku!='A'));self.assertFalse(self.d.stock.all())
 def test_missing_confirmation(self):
  with patch('app.vision_local.native') as native:
   self.assertRaises(ValueError,UI(self.d,'x').action,'work-ocr-import',{'_upload_names':['x']},[b'x']);native.assert_not_called()
 def test_missing_candidate_no_write(self):
  with patch('app.vision_local.native',return_value=self.suggest(['random product'])):
   UI(self.d,'x').action('work-ocr-import',{'confirmed':['yes'],'_upload_names':[self.files[0][0]]},[self.files[0][1]]);self.assertEqual(len(self.d.catalog.all()),1)
 def test_reject_other_chevy_lines(self):
  from app.market_match import screen
  for x in ("Flying Tiger", "Collectors Nationals", "Reverse Rake", "Legends Tour RLC", "11x", "RA Customs"):
   self.assertEqual(screen(self.car,"Hot Wheels Chevy Bel Air Gasser "+x)["status"],"reject")
 def test_visible_sales(self):
  r=sold.review(self.car,SALE,'2026-12-08');self.assertEqual([x['sale_price_eur'] for x in r],[None,'9.88']);self.assertEqual(r[1]['region'],'foreign');self.assertTrue(all(not x['verified'] for x in r));self.assertFalse(self.d.comps.all())
 def test_future_sale(self):self.assertRaises(ValueError,sold.review,self.car,SALE,'2026-10-01')
 def test_sold_preview_ui(self):
  _,_,html=UI(self.d,'x').action('work-sold-review',{'sku':['A'],'as_of':['2026-12-08'],'sold_text':[SALE]},[]);self.assertIn('kwota nieznana',html);self.assertFalse(self.d.comps.all())
