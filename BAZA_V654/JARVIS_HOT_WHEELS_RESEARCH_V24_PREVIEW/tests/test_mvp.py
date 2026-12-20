import base64, tempfile, unittest, sqlite3, json, zipfile
from pathlib import Path
from app.ui import Data, UI
from app.intake import add_car,review_car,attach_photos
from app.batch import prepare,review_bytes
from app.local_backup import backup
PNG=base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jRZkAAAAASUVORK5CYII=')
VALUES=dict(sku='SKU1',name='Test',casting='TEST CASTING',manufacturer='Hot Wheels',series='Test',year='2025',product_code='TEST01',variant='V1',color='red',package_condition='sealed',car_condition='new',source='synthetic')
class MVP(unittest.TestCase):
 def setUp(self):
  self.t=tempfile.TemporaryDirectory();self.root=Path(self.t.name);self.d=Data(self.root/'catalog.sqlite3',self.root/'photos');self.ui=UI(self.d,'token')
 def tearDown(self): self.d.close();self.t.cleanup()
 def car(self,sku='SKU1',confirmed=True): return add_car(self.d.catalog,self.d.photos,{**VALUES,'sku':sku},[PNG],confirmed)
 def receive(self,skus=['SKU1']): self.d.stock.receive('LOT','synthetic','2026-12-01','3','1','0',skus)
 def draft(self,sku='SKU1'): return dict(sku=sku,price='10',price_source='synthetic',condition_note_de='Fiktiver Testzustand',reviewed=True)
 def listed(self): self.car();self.receive();prepare(self.d.stock,[self.draft()]);self.d.stock.record_listed('SKU1','LIST','2026-12-02','RECORD_EXISTING_LISTING')
 def sold(self): self.listed();self.d.monitor.sale('LINE','SKU1','2026-12-03','synthetic','10','2','1','2','0.50','0','RECORD_ACTUAL_SALE')
 def refund(self): self.d.monitor.adjustment('REF','LINE','2026-12-04','synthetic','12','1','0')
 def return_unit(self):self.d.corrections.returned('EV','LINE','RETURN1','2026-12-04','synthetic','CONFIRM_POSSESSION_FULL_REFUND')
 def test_nav(self):
  from app.ui import NAV
  for path in NAV: self.assertIn(b'JARVIS',self.ui.page(path))
 def test_search(self): self.assertIn(b'LH_Sold',self.ui.page('/search',{'q':'Hot Wheels Test','max_price':'20'}))
 def test_escape(self): self.assertNotIn(b'<script>',self.ui.page('/',message='<script>'))
 def test_manual_calculation(self):
  fields={k:[v] for k,v in dict(purchase='4',inbound='0',other='0',fee_percent='0',fee_fixed_per_order='0',packing_per_order='0',outbound_per_order='0',target_profit='0',quantity='2',gross='5',days='90').items()}; self.assertIn('6.00',self.ui.action('calculate',fields,[])[2])
 def test_unknown_photo_intake(self):
  c=self.car(confirmed=False);self.assertEqual(c.confidence,'unknown');self.assertTrue(Path(c.photos[0]).exists());self.receive();self.assertEqual(self.d.stock.get(c.sku)['cost_eur'],'4.00')
 def test_bad_image(self):
  with self.assertRaises(ValueError): add_car(self.d.catalog,self.d.photos,VALUES,[b'not image'],True)
  self.assertEqual(self.d.catalog.all(),[])
 def test_confirm_without_photo(self):
  with self.assertRaises(ValueError): add_car(self.d.catalog,self.d.photos,VALUES,[],True)
 def test_review(self):
  self.car(confirmed=False);self.receive();c=review_car(self.d.stock,'SKU1',{},'CONFIRM_MANUAL_REVIEW');self.assertEqual(c.confidence,'confirmed')
 def test_duplicate_rolls_back(self):
  self.car();self.assertRaises(sqlite3.IntegrityError,self.car);self.assertEqual(len(list(self.d.photos.iterdir())),1)
 def test_attach_resets_confidence(self):self.car();self.assertEqual(attach_photos(self.d.stock,'SKU1',self.d.photos,[PNG]).confidence,'unknown')
 def test_atomic_batch(self):
  self.car();self.car('SKU2');self.receive(['SKU1']);
  with self.assertRaises(ValueError):prepare(self.d.stock,[self.draft(),self.draft('SKU2')]);
  self.assertEqual(self.d.stock.get('SKU1')['status'],'stock');self.assertEqual(self.d.stock.drafts(),[])
 def test_batch_export(self):
  self.car();self.car('SKU2');self.receive(['SKU1','SKU2']);prepare(self.d.stock,[self.draft(),self.draft('SKU2')]);p=json.loads(review_bytes(self.d.stock,['SKU1','SKU2']));self.assertEqual(len(p['drafts']),2);self.assertFalse(p['publish_permitted'])
 def test_withdraw_preserves_history(self):
  self.listed();self.d.monitor.observe_listing('OBS','SKU1','2026-12-02','synthetic','10','2');self.d.corrections.withdraw('EV','SKU1','2026-12-03','synthetic','CONFIRM_ALREADY_WITHDRAWN');self.assertEqual(self.d.stock.get('SKU1')['status'],'stock');self.assertIn('OBS',self.d.corrections.events()[0][-1]);prepare(self.d.stock,[self.draft()]);self.assertRaises(ValueError,self.d.stock.record_listed,'SKU1','NEW','2026-12-02','RECORD_EXISTING_LISTING');self.d.stock.record_listed('SKU1','NEW','2026-12-04','RECORD_EXISTING_LISTING');self.assertIsNone(self.d.monitor.report('2026-12-04')['currently_listed'][0]['last_observed_own_price'])
 def test_return_requires_full_refund(self):self.sold();self.assertRaises(ValueError,self.return_unit)
 def test_return_and_resale_accounting(self):
  self.sold();self.refund();self.return_unit();self.assertEqual(self.d.monitor.report('2026-12-04')['recorded_profit_before_tax_eur'],'-2.50');self.assertEqual(self.d.monitor.report('2026-12-03')['recorded_profit_before_tax_eur'],'4.50');self.assertEqual(self.d.catalog.get('RETURN1').confidence,'unknown');self.assertRaises(ValueError,self.return_unit);attach_photos(self.d.stock,'RETURN1',self.d.photos,[PNG]);review_car(self.d.stock,'RETURN1',{},'CONFIRM_MANUAL_REVIEW');prepare(self.d.stock,[self.draft('RETURN1')]);self.d.stock.record_listed('RETURN1','NEW','2026-12-05','RECORD_EXISTING_LISTING');self.d.monitor.sale('LINE2','RETURN1','2026-12-06','synthetic','10','2','1','2','0.50','0','RECORD_ACTUAL_SALE');self.assertEqual(self.d.monitor.report('2026-12-07')['recorded_profit_before_tax_eur'],'2.00')
 def test_backup(self):
  self.car();p=self.root/'backup.zip'; info=backup(self.root,p);self.assertFalse(info['external_or_missing_photo_references']);
  with zipfile.ZipFile(p) as z:self.assertIsNone(z.testzip());self.assertEqual(len(z.namelist()),4)
  self.assertRaises(FileExistsError,backup,self.root,p)
if __name__=='__main__':unittest.main()
