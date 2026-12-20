import io, json, tempfile, unittest, threading, re, importlib.util
from dataclasses import replace
from pathlib import Path
from urllib.request import build_opener, ProxyHandler, Request
from urllib.parse import urlencode
from app import variant_reference as ref, photo_compare as pc, quick_evidence as qe, collection_research as cr, offer_pricing as op
from app.catalog import Car
from app.comps import Comp
from app.ui import Data, UI, LocalServer, NAV
DAY='2026-12-07'
ROOT=Path(__file__).resolve().parents[1]/'examples'/'real_photos'
TITLE="Hot Wheels Custom '01 Acura Integra GSR weiß KW HW Speed Graphics 9/10 FYD03 OVP"
class Research60(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name);self.d=Data(self.root/'db',self.root/'photos');self.addCleanup(self.d.close)
  self.car=Car('A','Acura',"Custom '01 Acura Integra GSR",'Hot Wheels','HW Speed Graphics','2019','FYD03','9/10 KW','white','sealed','new',(),'test','confirmed');self.d.catalog.add_many([self.car])
 def row(self,**kw):
  d=dict(sku='A',url='https://www.ebay.de/itm/266591231438',title=TITLE,kind='active',price='5,50',shipping='2,50',date=DAY,evidence='manual_listing',note='SYNTHETIC TEST');d.update(kw);return d
 def sales(self,n=3,kind='sold',day=DAY):
  for i in range(n):self.d.comps.add_many([Comp('TEST'+str(i),'A',self.car.match_key(),kind,str(4+i),'2','EUR',day,'https://www.ebay.de/itm/'+str(123456789000+i),'manual_product_research' if kind=='sold' else 'manual_listing','SYNTHETIC TEST')])
 def test_reference_ten_photos(self):
  rows=ref.references();self.assertEqual(len(rows),26);self.assertEqual(len({r['photo'] for r in rows if r['photo']}),10);self.assertEqual(len({r['code'] for r in rows}),26)
 def test_acura_reference(self):
  r=ref.lookup('Acura Integra GSR',color='white');self.assertEqual([x['code'] for x in r],['FYD03']);self.assertFalse(r[0]['confirmed'])
 def test_supra_ambiguity(self):self.assertEqual({x['code'] for x in ref.lookup('Toyota Supra')},{'HKG87','HKL08','CFH90','CFJ41','HTB09'})
 def test_toyota_rerelease(self):self.assertEqual({x['code'] for x in ref.lookup('Toyota 4Runner')},{'GRM08','JDJ26'})
 def test_ref_wrong_model(self):self.assertEqual(ref.lookup('Ford Escort',code='FYB66'),[])
 def test_ref_bad_query(self):self.assertRaises(ValueError,ref.lookup,'custom')
 @unittest.skipUnless(importlib.util.find_spec('PIL'),'Optional Pillow not installed')
 def test_photo_identical(self):
  b=(ROOT/'photo_02.webp').read_bytes();r=pc.compare(b,b);self.assertTrue(r['exact_bytes']);self.assertEqual(r['layout_distance'],0);self.assertEqual(r['rgb_distance'],0);self.assertFalse(r['automatic_approval'])
 @unittest.skipUnless(importlib.util.find_spec('PIL'),'Optional Pillow not installed')
 def test_photo_transformed_ten(self):
  from PIL import Image
  refs=[(p.name,p.read_bytes()) for p in sorted(ROOT.glob('photo_*.webp'))]
  for name,blob in refs:
   with Image.open(io.BytesIO(blob)) as im:
    out=io.BytesIO();im.convert('RGB').resize((im.width//2,im.height//2)).save(out,'JPEG',quality=70)
   ranked=pc.rank(out.getvalue(),refs);self.assertEqual(ranked[0]['label'],name);self.assertFalse(ranked[0]['exact_bytes']);self.assertFalse(ranked[0]['automatic_approval'])
 @unittest.skipUnless(importlib.util.find_spec('PIL'),'Optional Pillow not installed')
 def test_photo_different(self):
  a,b=((ROOT/f'photo_{i:02}.webp').read_bytes() for i in (1,2));r=pc.compare(a,b);self.assertGreater(r['rgb_distance'],0);self.assertFalse(r['automatic_approval'])
 def test_photo_invalid(self):self.assertRaises(ValueError,pc.compare,b'wrong',b'wrong')
 def test_quick_preview_no_save(self):
  r=qe.preview(self.d.catalog,self.row(),DAY);self.assertTrue(r['eligible']);self.assertEqual(r['row']['price'],'5.50');self.assertEqual(self.d.comps.all(),[])
 def test_quick_unknown_sale(self):self.assertRaises(ValueError,qe.preview,self.d.catalog,self.row(kind='sold'),DAY)
 def test_quick_csv_escaping(self):
  r=qe.preview(self.d.catalog,self.row(note='test; test'),DAY);self.assertEqual(r['row']['note'],'test; test')
 def test_quick_invalid_variant(self):self.assertFalse(qe.preview(self.d.catalog,self.row(title='Ford FYD03'),DAY)['eligible'])
 def test_group_identical(self):
  self.d.catalog.add_many([replace(self.car,sku='B')]);r=cr.queue(self.d.catalog,self.d.comps,['A','B'],DAY);self.assertEqual(len(r),1);self.assertEqual(r[0]['quantity'],2);self.assertEqual(r[0]['missing'],3)
 def test_group_condition_distinct(self):
  self.d.catalog.add_many([replace(self.car,sku='B',package_condition='opened')]);self.assertEqual(len(cr.queue(self.d.catalog,self.d.comps,['A','B'],DAY)),2)
 def test_group_unconfirmed_not_shared(self):
  self.d.catalog.add_many([replace(self.car,sku='B',confidence='tentative'),replace(self.car,sku='C',confidence='tentative')]);r=cr.queue(self.d.catalog,self.d.comps,['A','B','C'],DAY);self.assertEqual(len(r),3);self.assertIsNone(r[1]['missing'])
 def test_group_priority(self):
  self.sales();self.d.catalog.add_many([replace(self.car,sku='B',package_condition='opened')]);r=cr.queue(self.d.catalog,self.d.comps,['A','B'],DAY);self.assertEqual(r[0]['sku'],'B');self.assertTrue(r[1]['ready'])
 def test_offer_sold_median(self):
  self.sales();r=op.proposals(self.d.catalog,self.d.comps,['A'],DAY)[0];self.assertEqual(r['price'],'5.00');self.assertEqual(r['price_low'],'4.00');self.assertEqual(r['price_high'],'6.00');self.assertEqual(len(r['evidence_ids']),3);self.assertFalse(r['publish_permitted']);self.assertTrue(r['review_required'])
 def test_offer_active_not_sold(self):self.sales(kind='active');self.assertIsNone(op.proposals(self.d.catalog,self.d.comps,['A'],DAY)[0]['price'])
 def test_offer_too_few(self):self.sales(2);self.assertIsNone(op.proposals(self.d.catalog,self.d.comps,['A'],DAY)[0]['price'])
 def test_offer_stale(self):self.sales(day='2026-01-01');self.assertIsNone(op.proposals(self.d.catalog,self.d.comps,['A'],DAY)[0]['price'])
 def test_offer_unconfirmed(self):
  self.sales();self.d.catalog.add_many([replace(self.car,sku='B',confidence='tentative')]);self.assertIsNone(op.proposals(self.d.catalog,self.d.comps,['B'],DAY)[0]['price'])
 def test_ui_new_page(self):
  ui=UI(self.d,'token');h=ui.page('/collection-research').decode();self.assertIn('Dodaj pojedynczy dowód',h);self.assertIn('Porównaj dwa zdjęcia',h)
  fields={k:[v] for k,v in self.row().items()};p,msg,h=ui.action('work-quick-evidence',fields,[]);self.assertIn('Zapis po ręcznym sprawdzeniu',h);self.assertEqual(self.d.comps.all(),[])
 def test_http_new_route(self):
  with LocalServer(self.root/'db',self.root/'photos') as server:
   t=threading.Thread(target=server.serve_forever);t.start();o=build_opener(ProxyHandler({}))
   try:
    for path in NAV:
     with o.open(server.url+path,timeout=5) as r:self.assertEqual(r.status,200)
    with o.open(server.url+'/collection-research',timeout=5) as r:token=re.search(r'name="csrf" value="([^"]+)"',r.read().decode()).group(1)
    for action,fields,expected in [('work-reference',{'casting':'Acura Integra GSR'},'FYD03'),('work-collection-queue',{'skus':'A','as_of':DAY},'Kolejka'),('work-price-proposals',{'skus':'A','as_of':DAY},'Brak danych')]:
     fields['csrf']=token
     with o.open(Request(server.url+'/'+action,data=urlencode(fields).encode(),headers={'Origin':server.url,'Sec-Fetch-Site':'same-origin'}),timeout=5) as r:self.assertIn(expected,r.read().decode())
   finally:server.shutdown();t.join()
