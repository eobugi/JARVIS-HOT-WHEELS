import json,tempfile,unittest
from pathlib import Path
from urllib.parse import parse_qs,urlsplit
from app import research_workbench as w
from app.ui import Data,UI
from app.profit import Costs
from app.catalog import Car
from app.comps import Comp
ROOT=Path(__file__).resolve().parents[1]/'examples'/'real_photos'
class Workbench(unittest.TestCase):
 def setUp(self):
  self.t=tempfile.TemporaryDirectory();self.addCleanup(self.t.cleanup);r=Path(self.t.name);self.d=Data(r/'db.sqlite',r/'photos');self.addCleanup(self.d.close);self.text=(ROOT/'observations.json').read_text();self.obs=json.loads(self.text);self.files=[(x['file'],(ROOT/x['file']).read_bytes()) for x in self.obs]
 def imports(self):return w.import_observations(self.d.catalog,self.d.photos,self.text,self.files,True)
 def costs(self):return Costs('10','0','0','0','0','0','0','0')
 def test_acura_query(self):
  r=self.obs[1];q=w.queries(r['casting'],r['series'],r['color'],r['markings'],r['code_candidate'],r['year_candidate']);self.assertEqual(q[0]['query'],'Hot Wheels Acura Integra GSR KW');self.assertEqual(parse_qs(urlsplit(q[0]['sold']).query)['LH_Sold'],['1']);self.assertIn('FYD03',q[1]['query'])
 def test_all_queries(self):
  for r in self.obs:self.assertGreaterEqual(len(w.queries(r['casting'],r['series'],r['color'],r['markings'])),2)
 def test_manifest(self):self.assertEqual([x['sha256'] for x in w.manifest(self.files)],[x['sha256'] for x in self.obs]);self.assertTrue(all(not x['casting'] for x in w.manifest(self.files)))
 def test_import_ten(self):
  r=self.imports();self.assertEqual(len(r),10);self.assertEqual(r[1].sku,'HW000002');self.assertEqual(r[1].product_code,'FYD03');self.assertTrue(all(c.confidence=='tentative' and not c.package_condition for c in r));self.assertEqual(len(self.d.stock.all()),0)
 def test_reversed_files(self):self.assertEqual(w.import_observations(self.d.catalog,self.d.photos,self.text,list(reversed(self.files)),True)[1].name,self.obs[1]['casting'])
 def test_reject_reimport(self):self.imports();self.assertRaises(ValueError,self.imports);self.assertEqual(len(self.d.catalog.all()),10)
 def test_hash_mismatch(self):
  rows=json.loads(self.text);rows[0]['sha256']='0'*64;self.assertRaises(ValueError,w.import_observations,self.d.catalog,self.d.photos,json.dumps(rows),self.files,True);self.assertEqual(self.d.catalog.all(),[])
 def test_unconfirmed(self):self.assertRaises(ValueError,w.import_observations,self.d.catalog,self.d.photos,self.text,self.files,False)
 def test_price_missing(self):
  rows=self.imports();out=w.price_coverage(self.d.catalog,self.d.comps,[c.sku for c in rows],'2026-12-07',self.costs(),90);self.assertEqual(out['priced'],0);self.assertIsNone(out['forecast'])
 def test_price_confirmed(self):
  c=Car('CONF','Car','Car','Hot Wheels','Series','2024','ABC12','variant','red','sealed','new',(),'test','confirmed');self.d.catalog.add_many([c]);
  for i,p in enumerate(['4','5','6']):self.d.comps.add_many([Comp(str(i),c.sku,c.match_key(),'sold',p,'0','EUR','2026-12-01',f'https://www.ebay.de/itm/{100+i}','synthetic','test')])
  out=w.price_coverage(self.d.catalog,self.d.comps,[c.sku],'2026-12-07',self.costs(),90,True);self.assertEqual(out['priced'],1);self.assertEqual(str(out['known_subtotal_eur']),'5.00');self.assertEqual(str(out['forecast']['profit_before_tax_eur']),'-6.00');self.assertIsNone(w.price_coverage(self.d.catalog,self.d.comps,[c.sku],'2026-12-07',self.costs(),90)['forecast'])
 def test_drafts(self):
  rows=self.imports();out=w.listing_previews(self.d.catalog,[c.sku for c in rows]);self.assertEqual(len(out),10);self.assertTrue(all(len(x['title'])<=80 and x['price'] is None and not x['publish_permitted'] for x in out));self.assertNotIn('FYD03',out[1]['title']);self.assertEqual(self.d.stock.drafts(),[])
 def test_ui(self):
  rows=self.imports();ui=UI(self.d,'test');self.assertIn('Analiza kolekcji',ui.page('/workbench').decode());path,msg,html=ui.action('work-search',{'casting':['Acura Integra GSR'],'markings':['KW']},[]);self.assertIn('Hot Wheels Acura Integra GSR KW',html);self.assertIn('Do ustalenia',ui.action('work-drafts',{'skus':[rows[0].sku]},[])[2])
 def test_http_real_import(self):
  import threading,uuid,re
  from urllib.request import build_opener,ProxyHandler,Request
  from urllib.parse import urlencode
  from urllib.error import HTTPError
  from app.ui import LocalServer
  root=Path(self.t.name)
  with LocalServer(root/'db.sqlite',root/'photos') as server:
   t=threading.Thread(target=server.serve_forever);t.start();o=build_opener(ProxyHandler({}))
   try:
    with o.open(server.url+'/workbench',timeout=5) as r:token=re.search(r'name="csrf" value="([^"]+)"',r.read().decode()).group(1);self.assertEqual(r.headers['Referrer-Policy'],'same-origin')
    boundary='test'+uuid.uuid4().hex;raw=b''
    for k,v in {'csrf':token,'confirmed':'yes','observations':self.text}.items():raw+=f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode()
    for name,b in reversed(self.files):raw+=f'--{boundary}\r\nContent-Disposition: form-data; name="photo"; filename="{name}"\r\nContent-Type: image/webp\r\n\r\n'.encode()+b+b'\r\n'
    raw+=f'--{boundary}--\r\n'.encode()
    req=Request(server.url+'/work-import',data=raw,headers={'Origin':server.url,'Sec-Fetch-Site':'same-origin','Content-Type':'multipart/form-data; boundary='+boundary})
    with o.open(req,timeout=10) as r:self.assertIn('Dodano 10 kandydatów',r.read().decode())
    with o.open(server.url+'/workbench?q=Acura',timeout=5) as r:self.assertIn('HW000002',r.read().decode())
    form={'csrf':token,'purchase':'300','inbound':'40','quantity':'200','gross':'5','days':'90','other':'0','fee_percent':'10','fee_fixed_per_order':'0','packing_per_order':'0,5','outbound_per_order':'0','target_profit':'300'}
    with o.open(Request(server.url+'/calculate',data=urlencode(form).encode(),headers={'Origin':server.url,'Sec-Fetch-Site':'same-origin'}),timeout=5) as r:self.assertIn('460.00',r.read().decode())
    with self.assertRaises(HTTPError) as err:o.open(Request(server.url+'/calculate',data=urlencode(form).encode(),headers={'Origin':'null'}),timeout=5)
    self.assertEqual(err.exception.code,403)
   finally:server.shutdown();t.join()
 def test_partial_coverage(self):
  rows=self.imports();c=Car('CONF','Car','Car','Hot Wheels','Series','2024','ABC12','variant','red','sealed','new',(),'test','confirmed');self.d.catalog.add_many([c]);
  for i,p in enumerate(['4','5','6']):self.d.comps.add_many([Comp(str(i),c.sku,c.match_key(),'sold',p,'0','EUR','2026-12-01',f'https://www.ebay.de/itm/{100+i}','synthetic','test')])
  out=w.price_coverage(self.d.catalog,self.d.comps,[c.sku,rows[0].sku],'2026-12-07',self.costs(),90,True);self.assertEqual(out['priced'],1);self.assertEqual(out['total'],2);self.assertIsNone(out['forecast']);self.assertEqual(str(out['known_subtotal_eur']),'5.00')
