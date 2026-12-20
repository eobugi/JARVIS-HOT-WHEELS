import io,json,tempfile,unittest,zipfile,copy,threading,re
from datetime import date
from pathlib import Path
from hashlib import sha256
from dataclasses import replace
from urllib.request import build_opener,ProxyHandler,Request
from urllib.parse import urlencode
from app import market_union,lot_screen,paired_import,photo_export,approved_prices,offer_pricing,research_workbench
from app.ui import Data,UI,LocalServer,NAV
from app.catalog import Car
from app.comps import Comp
ROOT=Path(__file__).resolve().parents[1]/'examples'/'real_photos'
DAY=date.today().isoformat(); STAMP=DAY+'T12:00:00+01:00'
class Market65(unittest.TestCase):
 def setUp(self):
  self.t=tempfile.TemporaryDirectory();self.addCleanup(self.t.cleanup);self.root=Path(self.t.name);self.d=Data(self.root/'db',self.root/'photos');self.addCleanup(self.d.close)
  self.c=Car('A','Acura','Acura Integra GSR','Hot Wheels','HW Speed Graphics','2019','FYD03','9/10 KW','white','sealed','new',(),'test','confirmed');self.d.catalog.add_many([self.c])
 def offer(self,i='100000000001',title='Hot Wheels Sammlung 200 Stück',price='200',opts=None):
  return dict(itemId='v1|'+i+'|0',title=title,itemWebUrl='https://www.ebay.de/itm/'+i,itemLocation={'country':'DE'},buyingOptions=opts or ['FIXED_PRICE'],price={'value':price,'currency':'EUR'},shippingOptions=[{'shippingCostType':'FIXED','shippingCost':{'value':'10','currency':'EUR'}}])
 def page(self,q,*rows):return dict(query=q,response=dict(total=len(rows),itemSummaries=list(rows)))
 def merge(self,*pages,car=None):return market_union.merge(json.dumps(pages),STAMP,'synthetic',car)
 def test_union_duplicates(self):
  o=self.offer();r=self.merge(self.page('a',o),self.page('b',o));self.assertEqual(len(r['rows']),1);self.assertEqual(r['rows'][0]['queries'],['a','b']);self.assertFalse(r['sale_inference'])
 def test_union_conflict(self):
  r=self.merge(self.page('a',self.offer()),self.page('b',self.offer(price='201')));self.assertEqual(r['conflicts'],1);self.assertIsNone(lot_screen.triage(r['rows'],'2')[0]['unit_eur'])
 def test_union_exact_variant(self):
  r=self.merge(self.page('a',self.offer(title='Ford Escort FYD03'),self.offer('100000000002',title='Hot Wheels Acura Integra GSR KW FYD03 weiß')),car=self.c);self.assertEqual([x['screen']['status'] for x in r['rows']],['candidate','reject'])
 def test_union_query_duplicate(self):self.assertRaises(ValueError,self.merge,self.page('a'),self.page('a'))
 def test_union_empty(self):self.assertRaises(ValueError,self.merge)
 def test_lot_quantity(self):self.assertEqual(lot_screen.quantity_hint('Hot Wheels 200 Stück 1:64 2023'),200)
 def test_lot_ambiguous(self):
  for s in ['Hot Wheels ca. 200 Stück','Hot Wheels 100-200 Stück','Hot Wheels 1:64 2023 4/10','Hot Wheels 200 Stück zur Auswahl','Hot Wheels 200 Stück 100 Autos']:self.assertIsNone(lot_screen.quantity_hint(s),s)
 def test_lot_unit_cost(self):
  r=self.merge(self.page('a',self.offer()));x=lot_screen.triage(r['rows'],'1.05')[0];self.assertEqual(x['unit_eur'],'1.05');self.assertTrue(x['within_budget']);self.assertIsNone(x['profit_estimate'])
 def test_lot_bid_not_fixed(self):
  r=self.merge(self.page('a',self.offer(opts=['AUCTION'])));self.assertIsNone(lot_screen.triage(r['rows'],'2')[0]['unit_eur'])
 def test_lot_missing_shipping(self):
  o=self.offer();o['shippingOptions']=[];r=self.merge(self.page('a',o));self.assertIsNone(lot_screen.triage(r['rows'],'2')[0]['unit_eur'])
 def inputs(self):
  a=(ROOT/'photo_01.webp').read_bytes();b=(ROOT/'photo_02.webp').read_bytes();rows=research_workbench.manifest([('front.webp',a)]);rows[0]['casting']='Mazda';return json.dumps(rows),json.dumps({'front.webp':'back.webp'}),[('front.webp',a),('back.webp',b)]
 def test_pair_import(self):
  obs,m,files=self.inputs();c=paired_import.pair_import(self.d.catalog,self.d.photos,obs,m,files,True)[0];self.assertEqual(c.sku,'HW000001');self.assertEqual(c.confidence,'tentative');self.assertEqual([Path(p).read_bytes() for p in c.photos],[b for _,b in files]);self.assertEqual(self.d.stock.all(),[])
 def test_pair_unapproved(self):self.assertRaises(ValueError,paired_import.pair_import,self.d.catalog,self.d.photos,*self.inputs(),False)
 def test_pair_duplicate(self):
  obs,m,files=self.inputs();files[1]=('back.webp',files[0][1]);self.assertRaises(ValueError,paired_import.pair_import,self.d.catalog,self.d.photos,obs,m,files,True);self.assertEqual(len(self.d.catalog.all()),1)
 def test_pair_wrong_mapping(self):
  obs,m,files=self.inputs();self.assertRaises(ValueError,paired_import.pair_import,self.d.catalog,self.d.photos,obs,'{"front.webp":"front.webp"}',files,True)
 def test_pair_duplicate_mapping_keys(self):
  obs,m,files=self.inputs();self.assertRaises(ValueError,paired_import.pair_import,self.d.catalog,self.d.photos,obs,'{"front.webp":"back.webp","front.webp":"back.webp"}',files,True);self.assertEqual(len(self.d.catalog.all()),1)
 def test_pair_ui_mismatched_names(self):
  self.assertRaises(ValueError,UI(self.d,'csrf').action,'work-pair-import',{'confirmed':['yes'],'_upload_names':['front.webp']},[])
 def test_pair_existing_reject(self):
  paired_import.pair_import(self.d.catalog,self.d.photos,*self.inputs(),True);self.assertRaises(ValueError,paired_import.pair_import,self.d.catalog,self.d.photos,*self.inputs(),True);self.assertEqual(len(self.d.catalog.all()),2)
 def real_photo(self):
  b=(ROOT/'photo_02.webp').read_bytes();self.d.photos.mkdir(exist_ok=True);p=self.d.photos/(sha256(b).hexdigest()+'.webp');p.write_bytes(b);c=replace(self.c,photos=(str(p),));self.d.catalog.db.execute('UPDATE cars SET payload=? WHERE sku=?',(json.dumps(c.__dict__),c.sku));self.d.catalog.db.commit();return p,c
 def test_export_real(self):
  p,c=self.real_photo();original=p.read_bytes();data=photo_export.prepare(self.d.catalog,self.d.photos,['A']);z=zipfile.ZipFile(io.BytesIO(data));r=json.loads(z.read('manifest.json'))['photos'][0];self.assertEqual(r['original_sha256'],sha256(original).hexdigest());self.assertEqual(p.read_bytes(),original);self.assertLessEqual(max(r['width'],r['height']),1600);self.assertTrue(z.read(r['file']).startswith(b'\xff\xd8'));self.assertIsNone(z.testzip())
 def test_export_tampered(self):
  p,c=self.real_photo();p.write_bytes(b'wrong');self.assertRaises(ValueError,photo_export.prepare,self.d.catalog,self.d.photos,['A'])
 def test_export_no_photo(self):self.assertRaises(ValueError,photo_export.prepare,self.d.catalog,self.d.photos,['A'])
 def priced(self):
  p,c=self.real_photo();self.d.stock.receive('lot','test',DAY,'3','0','0',['A']);self.d.comps.add_many([Comp('S'+str(i),'A',c.match_key(),'sold',str(5+i),'2','EUR',DAY,'https://www.ebay.de/itm/'+str(123456789000+i),'manual_product_research','SYNTHETIC TEST') for i in range(3)]);r=offer_pricing.proposals(self.d.catalog,self.d.comps,['A'],DAY)[0];return dict(sku='A',price=r['price'],evidence_ids=r['evidence_ids'],condition_note_de='Karte geprüft.')
 def test_approval_local(self):
  r=self.priced();d=approved_prices.save(self.d.stock,self.d.comps,self.d.photos,[r],DAY,True)[0];self.assertEqual(d['price_eur'],'6.00');self.assertFalse(d['publish_permitted']);self.assertEqual(self.d.stock.get('A')['status'],'draft')
 def test_approval_stale(self):
  r=self.priced();r['price']='9';self.assertRaises(ValueError,approved_prices.save,self.d.stock,self.d.comps,self.d.photos,[r],DAY,True);self.assertEqual(self.d.stock.drafts(),[])
 def test_approval_missing_consent(self):
  r=self.priced();self.assertRaises(ValueError,approved_prices.save,self.d.stock,self.d.comps,self.d.photos,[r],DAY,False)
 def test_approval_evidence_ids(self):
  r=self.priced();r['evidence_ids']=[];self.assertRaises(ValueError,approved_prices.save,self.d.stock,self.d.comps,self.d.photos,[r],DAY,True)
 def test_ui_proposal(self):
  r=self.priced();p,m,h=UI(self.d,'csrf').action('work-price-proposals',{'skus':['A'],'as_of':[DAY]},[]);self.assertIn('selected_sku',h);self.assertIn('Zapisz lokalne szkice',h);self.assertEqual(self.d.stock.drafts(),[])
 def test_http_new_route(self):
  self.real_photo()
  with LocalServer(self.root/'db',self.root/'photos') as server:
   t=threading.Thread(target=server.serve_forever);t.start();o=build_opener(ProxyHandler({}))
   try:
    for path in NAV:
     with o.open(server.url+path,timeout=5) as r:self.assertEqual(r.status,200)
    with o.open(server.url+'/market-batch') as r:token=re.search(r'name="csrf" value="([^"]+)"',r.read().decode()).group(1)
    fields={'csrf':token,'skus':'A'}
    with o.open(Request(server.url+'/work-photo-export',data=urlencode(fields).encode(),headers={'Origin':server.url,'Sec-Fetch-Site':'same-origin'})) as r:self.assertEqual(r.headers.get_content_type(),'application/zip');self.assertIn('jarvis-photos.zip',r.headers['Content-Disposition']);self.assertIsNone(zipfile.ZipFile(io.BytesIO(r.read())).testzip())
   finally:server.shutdown();t.join()
