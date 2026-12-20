import unittest,tempfile
from pathlib import Path
from dataclasses import replace
from app import variant_reference as ref,sold_review90 as sold
from app.catalog import Car
from app.ui import Data,UI
from test_ebay90 import SALE

class Ebay100(unittest.TestCase):
 def setUp(self):
  t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);p=Path(t.name);self.d=Data(p/'db',p/'photos');self.addCleanup(self.d.close)
  self.car=Car('A','Honda',"Custom '70 Honda N600",'Hot Wheels','HW J-Imports','','','1/10','','','',(),'OCR','tentative');self.d.catalog.add_many([self.car])
 def test_new_references(self):
  refs={r['code']:r for r in ref.references()};self.assertEqual(len(refs),26);self.assertEqual(refs['FYD11']['year'],'2019');self.assertEqual(refs['HTB09']['collector_no'],'232/250');self.assertIn('Super Treasure Hunt',refs['CFJ41']['note'])
 def test_honda_conflict(self):
  r=ref.review_options(self.car)[0];self.assertEqual(r['code'],'GTB82');self.assertIn('numer podserii',r['conflicts']);self.assertFalse(r['confirmed'])
 def test_falcon_conflict(self):
  r=ref.review_options(replace(self.car,casting="'73 Ford Falcon XB",series='HW Flames'))[0];self.assertIn('numer podserii',r['conflicts'])
 def test_annual_number_and_casting(self):
  c=replace(self.car,casting='Toyota Supra',series="HW: The '90s",variant='8/10',source='Numer kolekcjonerski: 232/250.')
  rows=ref.review_options(c);self.assertEqual(rows[0]['code'],'HTB09');self.assertIn('numer roczny',rows[0]['agreements']);self.assertFalse(rows[0]['conflicts']);self.assertNotIn('HKG87',[r['code'] for r in rows])
 def test_red_supra_rare_ambiguous(self):
  c=replace(self.car,casting='Toyota Supra',series='HW Workshop',variant='',source='OCR');rows=ref.review_options(c);self.assertEqual({r['code'] for r in rows if not r['conflicts']},{'CFH90','CFJ41'})
 def test_explicit_code_conflict(self):
  c=replace(self.car,variant='7/10',product_code='ZZZ99');self.assertIn('kod',ref.review_options(c)[0]['conflicts'])
 def test_prefill_no_save_or_condition_guess(self):
  c=replace(self.car,variant='7/10');r=ref.prefill(c,'GTB82');self.assertEqual(r.product_code,'GTB82');self.assertEqual(r.confidence,'tentative');self.assertEqual(r.package_condition,'');self.assertEqual(r.car_condition,'');self.assertFalse(self.d.catalog.get('A').product_code)
 def test_prefill_conflict_block(self):self.assertRaises(ValueError,ref.prefill,self.car,'GTB82')
 def test_prefill_wrong_car(self):self.assertRaises(ValueError,ref.prefill,self.car,'HTB09')
 def test_prefill_form(self):
  c=replace(self.car,sku='B',variant='7/10');self.d.catalog.add_many([c]);h=UI(self.d,'x').page('/catalog',{'edit':'B','ref_code':'GTB82'}).decode();self.assertIn('nie zapisano zmian',h);self.assertIn('value="GTB82"',h);self.assertFalse(self.d.catalog.get('B').product_code)
 def test_market_conflicts_ui(self):
  h=UI(self.d,'x').page('/market-research',{'sku':'A'}).decode();self.assertIn('GTB82',h);self.assertIn('konflikty: numer podserii',h);self.assertNotIn('Wypełnij podgląd',h)
 def test_market_prefill_link(self):
  self.d.catalog.add_many([replace(self.car,sku='B',variant='7/10')]);h=UI(self.d,'x').page('/market-research',{'sku':'B'}).decode();self.assertIn('Wypełnij podgląd',h)
 def test_sale_summary(self):
  c=replace(self.car,casting="'55 Chevy Bel Air Gasser",series='HW Workshop',color='blue',variant='');rows=sold.review(c,SALE+'\n'+SALE,'2026-12-08');s=sold.summarize_review(rows);self.assertEqual(s['foreign']['visible'],1);self.assertEqual(s['foreign']['duplicates'],1);self.assertEqual(s['unknown']['unknown'],1);self.assertEqual(s['unknown']['duplicates'],1);self.assertFalse(self.d.comps.all())
 def test_reject_not_counted(self):
  rows=sold.review(self.car,SALE,'2026-12-08');s=sold.summarize_review(rows);self.assertEqual(sum(r['rejected'] for r in s.values()),2);self.assertEqual(sum(r['visible'] for r in s.values()),0)
 def test_queue(self):
  h=UI(self.d,'x').page('/market-research').decode();self.assertIn('Kolejka identyfikacji i wyceny',h);self.assertIn('GTB82',h);self.assertIn('sku=A',h)
 def test_pagination(self):
  self.d.catalog.add_many([replace(self.car,sku=f'B{i:02}') for i in range(25)]);h=UI(self.d,'x').page('/market-research',{'page':'2'}).decode();self.assertIn('Strona 2/2',h);self.assertIn('sku=B24',h);self.assertNotIn('sku=A',h)
 def test_no_model_tokens(self):self.assertEqual(ref.review_options(replace(self.car,casting='Custom')),[])
 def test_replay_second_batch_has_catalog_candidates(self):
  from app.ocr_candidates90 import candidate
  from test_ebay90 import TEXTS
  for raw in TEXTS:
   ob=candidate([raw]);self.assertIsNotNone(ob)
   c=replace(self.car,casting=ob['casting'],series=ob['series'],variant=ob['series_no'],source=ob['notes'])
   self.assertTrue(ref.review_options(c),raw)
