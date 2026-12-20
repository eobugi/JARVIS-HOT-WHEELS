import unittest,tempfile,json,sqlite3,zipfile,io,csv
from pathlib import Path
from hashlib import sha256
from app.ui import Data,UI
from app import mass_intake,price_import,audit
from app.local_backup import backup
from app.local_restore import restore,verify
from app.intake import add_car
from app.batch import prepare
from app.profit import Costs
from app.comps import Comp
from test_mvp import VALUES,PNG

def csvtext(header,rows):
 s=io.StringIO();w=csv.writer(s,delimiter=';');w.writerow(header);w.writerows(rows);return s.getvalue()
class Scale(unittest.TestCase):
 def setUp(self):
  self.t=tempfile.TemporaryDirectory();self.root=Path(self.t.name);self.d=Data(self.root/'catalog.sqlite3',self.root/'photos');self.ui=UI(self.d,'token')
 def tearDown(self): self.d.close();self.t.cleanup()
 def mass(self,n=200,expected=None,confirmed=True,lot='LOT'):
  text=csvtext(mass_intake.HEADER,[[n,'Test','synthetic','','Hot Wheels','','','','','','','']]);return mass_intake.receive(self.d.stock,text,lot,'synthetic','2026-12-01','300.01','40','0',n if expected is None else expected,confirmed)
 def car(self):return add_car(self.d.catalog,self.d.photos,VALUES,[PNG],True)
 def lots(self):
  return [dict(lot_id='L'+str(i),title='Fiction',url='https://www.ebay.de/itm/TESTLOT'+str(i),observed_on='2026-12-01',purchase=str(i*10),inbound='0',quantity=3,items={'SKU1':3} if i!=3 else {}) for i in (1,2,3)]
 def comps(self,kind='sold',evidence='manual_product_research',count=3):
  return csvtext(price_import.HEADER,[[str(i),'SKU1',kind,str(10+i),'0','2026-12-01','https://www.ebay.de/itm/TESTPRICE'+str(i),evidence,'synthetic fixture exercising manual workflow'] for i in range(count)])
 def costs(self):return Costs('0','0','0','0','0','0','0','0')
 def test_mass_200_exact(self):
  r=self.mass();self.assertEqual(r['quantity'],200);self.assertEqual(len({x.sku for x in self.d.catalog.all()}),200);self.assertTrue(all(x.confidence=='unknown' for x in self.d.catalog.all()));self.assertEqual(self.d.catalog.db.execute('SELECT SUM(cost) FROM units').fetchone()[0],34001)
 def test_mass_1000(self):self.mass(1000);self.assertEqual(len(self.d.stock.all()),1000)
 def test_mass_limit(self):self.assertRaises(ValueError,self.mass,1001);self.assertEqual(self.d.stock.all(),[])
 def test_mass_mismatch(self):self.assertRaises(ValueError,self.mass,200,199);self.assertEqual(self.d.catalog.all(),[])
 def test_mass_no_confirmation(self):self.assertRaises(ValueError,self.mass,200,None,False)
 def test_mass_duplicate_atomic(self):self.mass(2);self.assertRaises(sqlite3.IntegrityError,self.mass,3);self.assertEqual(len(self.d.catalog.all()),2)
 def test_mass_invalid_second_row(self):
  text=csvtext(mass_intake.HEADER,[[2,'Test','synthetic','','','','','','','','',''],[1,'','synthetic','','','','','','','','','']]);self.assertRaises(ValueError,mass_intake.receive,self.d.stock,text,'X','s','2026-12-01','1','0','0',3,True);self.assertEqual(self.d.catalog.all(),[])
 def test_rank_and_missing(self):
  self.car();price_import.store(self.d.comps,self.comps(),'2026-12-07',True);self.d.opportunities.add(json.dumps(self.lots()));r=self.d.opportunities.evaluate(self.d.comps,self.costs(),'2026-12-07',90);self.assertEqual([x['lot_id'] for x in r['ranked']],['L1','L2']);self.assertEqual(r['unranked'][0]['lot_id'],'L3');self.assertEqual(str(r['ranked'][0]['forecast']['conservative']['profit_before_tax_eur']),'20.00')
 def test_rank_active_only(self):
  self.car();price_import.store(self.d.comps,self.comps('active','manual_listing'),'2026-12-07',True);self.d.opportunities.add(json.dumps(self.lots()));self.assertEqual(len(self.d.opportunities.evaluate(self.d.comps,self.costs(),'2026-12-07',90)['ranked']),0)
 def test_rank_duplicate(self):
  self.car();self.d.opportunities.add(json.dumps(self.lots()));self.assertRaises(ValueError,self.d.opportunities.add,json.dumps(self.lots()));self.assertEqual(len(self.d.opportunities.all()),3)
 def test_rank_unknown_sku(self):self.assertRaises(ValueError,self.d.opportunities.add,json.dumps(self.lots()));self.assertEqual(self.d.opportunities.all(),[])
 def test_rank_remove_confirmation(self):self.car();self.d.opportunities.add(json.dumps(self.lots()));self.assertRaises(ValueError,self.d.opportunities.delete,'L1',False);self.d.opportunities.delete('L1',True);self.assertEqual(len(self.d.opportunities.all()),2)
 def test_comps_no_confirmation(self):self.car();self.assertRaises(ValueError,price_import.store,self.d.comps,self.comps(),'2026-12-07',False)
 def test_comps_no_actual_price(self):self.car();self.assertRaises(ValueError,price_import.store,self.d.comps,self.comps('sold','manual_listing'),'2026-12-07',True)
 def test_comps_duplicate_atomic(self):
  self.car();price_import.store(self.d.comps,self.comps(count=1),'2026-12-07',True);self.assertRaises(ValueError,price_import.store,self.d.comps,self.comps(),'2026-12-07',True);self.assertEqual(len(self.d.comps.all()),1)
 def test_comps_future(self):self.car();self.assertRaises(ValueError,price_import.store,self.d.comps,self.comps(),'2026-11-30',True)
 def test_comps_no_aggregate(self):self.car();self.assertRaises(ValueError,price_import.store,self.d.comps,self.comps().replace('itm/TESTPRICE0','sch/i.html'),'2026-12-07',True)
 def test_comps_legacy_aggregate_excluded(self):
  c=self.car();self.d.comps.add_many([Comp('X',c.sku,c.match_key(),'sold','10','0','EUR','2026-12-01','https://www.ebay.de/sch/i.html','manual_product_research','fixture')]);self.assertEqual(self.d.comps.summarize(c.sku,'2026-12-07')['sold']['count'],0)
 def test_audit_unknown_review(self):self.mass(2);r=audit.inspect(self.d.catalog.db,self.d.photos);self.assertTrue(r['ok']);self.assertEqual(len(r['warnings']),2)
 def test_audit_photo_corrupt(self):c=self.car();Path(c.photos[0]).write_bytes(b'changed');self.assertFalse(audit.inspect(self.d.catalog.db,self.d.photos)['ok'])
 def test_audit_cost_mismatch(self):self.mass(2);self.d.catalog.db.execute('UPDATE purchases SET total=0');self.assertIn('LOT_COST_MISMATCH',[r['code'] for r in audit.inspect(self.d.catalog.db,self.d.photos)['errors']])
 def test_audit_sold_missing(self):self.mass(2);self.d.catalog.db.execute("UPDATE units SET status='sold'");self.assertIn('SALE_STATUS',[r['code'] for r in audit.inspect(self.d.catalog.db,self.d.photos)['errors']])
 def make_backup(self):
  c=self.car();self.d.stock.receive('LOT','synthetic','2026-12-01','3','1','0',[c.sku]);prepare(self.d.stock,[dict(sku=c.sku,price='10',price_source='fixture',condition_note_de='Test',reviewed=True)]);p=self.root/'backup.zip';backup(self.root,p);return p,sha256(p.read_bytes()).hexdigest()
 def test_restore_draft_and_photo(self):
  p,h=self.make_backup();dest=self.root/'new';r=restore(p,dest,h,'RESTORE_TO_NEW_DIRECTORY');self.assertFalse(r['activated']);d=Data(dest/'catalog.sqlite3',dest/'photos');
  try:
   c=d.catalog.get('SKU1');self.assertEqual(Path(c.photos[0]).parent,dest/'photos');self.assertEqual(Path(c.photos[0]).read_bytes(),PNG);self.assertEqual(d.stock.drafts()[0]['photos'][0]['path'],c.photos[0]);self.assertTrue(audit.inspect(d.catalog.db,d.photos)['ok']);self.assertEqual(Path(self.d.catalog.get('SKU1').photos[0]).parent,self.d.photos)
  finally:d.close()
 def test_restore_wrong_pin(self):p,h=self.make_backup();self.assertRaises(ValueError,restore,p,self.root/'new','0'*64,'RESTORE_TO_NEW_DIRECTORY');self.assertFalse((self.root/'new').exists())
 def test_restore_no_overwrite(self):p,h=self.make_backup();self.assertRaises(ValueError,restore,p,self.root,h,'RESTORE_TO_NEW_DIRECTORY');self.assertTrue((self.root/'catalog.sqlite3').exists())
 def test_restore_no_confirmation(self):p,h=self.make_backup();self.assertRaises(ValueError,restore,p,self.root/'new',h,'')
 def test_restore_missing_photos(self):c=self.car();Path(c.photos[0]).unlink();p=self.root/'backup.zip';backup(self.root,p);self.assertRaises(ValueError,restore,p,self.root/'new',sha256(p.read_bytes()).hexdigest(),'RESTORE_TO_NEW_DIRECTORY')
 def test_restore_bad_zip_path(self):
  p,h=self.make_backup()
  # separate adversarial test copy
  with zipfile.ZipFile(p,'a') as z:z.writestr('../escape','bad')
  self.assertRaises(ValueError,verify,p,sha256(p.read_bytes()).hexdigest())
 def test_ui_new_routes(self):
  for path,needle in [('/stock','Szybkie przyjęcie'),('/search','Ranking zapisanych'),('/prices','Import wielu'),('/quality','Kontrola tylko')]:self.assertIn(needle,self.ui.page(path).decode())
 def test_ui_single_opportunity(self):
  self.car();v={k:[str(v)] for k,v in self.lots()[0].items() if k!='items'};v['qty_SKU1']=['3'];self.assertEqual(self.ui.action('save-one-lot',v,[])[0],'/search');self.assertEqual(self.d.opportunities.all()[0].items,{'SKU1':3})

class HTTPScale(unittest.TestCase):
 def setUp(self):
  import threading,re
  from app.ui import LocalServer
  self.t=tempfile.TemporaryDirectory();self.root=Path(self.t.name);self.server=LocalServer(self.root/'catalog.sqlite3',self.root/'photos');self.thread=threading.Thread(target=self.server.serve_forever);self.thread.start();self.url=self.server.url;self.token=re.search(r'name="csrf" value="([^"]+)"',self.get('/stock')).group(1)
 def tearDown(self):self.server.shutdown();self.server.server_close();self.thread.join();self.t.cleanup()
 def get(self,path):
  from urllib.request import urlopen
  with urlopen(self.url+path,timeout=10) as r:return r.read().decode()
 def post(self,path,values):
  from urllib.request import Request,urlopen
  from urllib.parse import urlencode
  raw=urlencode({'csrf':self.token,**values}).encode()
  with urlopen(Request(self.url+path,data=raw,headers={'Content-Type':'application/x-www-form-urlencoded','Origin':self.url}),timeout=10) as r:return r.read().decode()
 def test_http_mass_and_audit(self):
  body=self.post('/mass-simple',dict(lot_id='L',source='fixture',purchased_on='2026-12-01',expected='200',name='Nieznany model',purchase='300.01',inbound='40',other='0',confirmed='yes'));self.assertIn('Przyjęto 200 sztuk',body);self.assertIn('REVIEW_REQUIRED',self.get('/quality'))
  db=sqlite3.connect(self.root/'catalog.sqlite3');self.assertEqual(db.execute('SELECT COUNT(*),SUM(cost) FROM units').fetchone(),(200,34001));db.close()
 def test_http_ranking_no_data(self):
  body=self.post('/save-one-lot',dict(lot_id='L',title='Fixture',url='https://www.ebay.de/itm/TESTLOT',observed_on='2026-12-01',purchase='100',inbound='0',quantity='200'));self.assertIn('Zapisano okazję',body)
  body=self.post('/rank-lots',dict(other='0',fee_percent='0',fee_fixed_per_order='0',packing_per_order='0',outbound_per_order='0',target_profit='0',as_of='2026-12-07',days='90',buyer_shipping='0'));self.assertIn('Brak wyceny',body)
 def test_http_invalid_import(self):
  from urllib.error import HTTPError
  with self.assertRaises(HTTPError) as e:self.post('/import-comps',dict(rows='invalid',as_of='2026-12-07',confirmed='yes'))
  self.assertEqual(e.exception.code,400)
