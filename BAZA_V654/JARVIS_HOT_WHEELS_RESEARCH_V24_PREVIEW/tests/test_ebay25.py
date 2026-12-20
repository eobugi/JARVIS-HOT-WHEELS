import unittest,tempfile
from pathlib import Path
from dataclasses import replace
from app.ui import Data,UI
from app.intake import add_car
from app import candidates,photo_batch,review_queue,partial_profit,acceptance
from app.profit import Costs
from test_mvp import VALUES,PNG

class BatchReview(unittest.TestCase):
 def setUp(self):
  self.t=tempfile.TemporaryDirectory();self.root=Path(self.t.name);self.d=Data(self.root/'catalog.sqlite3',self.root/'photos');self.ui=UI(self.d,'token')
  self.ref=add_car(self.d.catalog,self.d.photos,VALUES,[PNG],True)
  self.a=add_car(self.d.catalog,self.d.photos,dict(VALUES,sku='A'),[],False)
  self.b=add_car(self.d.catalog,self.d.photos,dict(VALUES,sku='B'),[],False)
  self.d.stock.receive('LOT','fixture','2026-12-01','10','0','0',['A','B'])
 def tearDown(self):self.d.close();self.t.cleanup()
 def test_candidate_exact(self):
  r=candidates.suggest(self.d.catalog,'A',{'product_code':self.ref.product_code.lower()});self.assertEqual(r['distinct_count'],1);self.assertFalse(r['confirmed']);self.assertEqual(self.d.catalog.get('A').confidence,'unknown')
 def test_candidate_conflict(self):self.assertEqual(candidates.suggest(self.d.catalog,'A',{'product_code':self.ref.product_code,'color':'impossible'})['distinct_count'],0)
 def test_candidate_needs_identifier(self):self.assertRaises(ValueError,candidates.suggest,self.d.catalog,'A',{'color':'red'})
 def test_candidate_multiple_variants(self):
  self.d.catalog.add_many([replace(self.ref,sku='REF2',variant='another')]);self.assertEqual(candidates.suggest(self.d.catalog,'A',{'casting':self.ref.casting})['distinct_count'],2)
 def test_candidate_group_duplicates(self):
  self.d.catalog.add_many([replace(self.ref,sku='REF2')]);r=candidates.suggest(self.d.catalog,'A',{'casting':self.ref.casting});self.assertEqual(r['distinct_count'],1);self.assertEqual(r['candidates'][0]['references'],2)
 def test_map_reordered(self):self.assertEqual(photo_batch.map_files('a.png;A\nb.png;B',['b.png','a.png']),['B','A'])
 def test_map_missing(self):self.assertRaises(ValueError,photo_batch.map_files,'a.png;A',['b.png'])
 def test_map_duplicate(self):self.assertRaises(ValueError,photo_batch.map_files,'a.png;A',['a.png','a.png'])
 def test_photo_batch(self):
  r=photo_batch.append_batch(self.d.stock,self.d.photos,['A','B'],[PNG+b'a',PNG+b'b'],True);self.assertEqual(r['units'],2);self.assertEqual(len(self.d.catalog.get('A').photos),1);self.assertEqual(self.d.catalog.get('B').confidence,'unknown')
 def test_photo_append(self):
  photo_batch.append_batch(self.d.stock,self.d.photos,['A'],[PNG+b'a'],True);photo_batch.append_batch(self.d.stock,self.d.photos,['A'],[PNG+b'b'],True);self.assertEqual(len(self.d.catalog.get('A').photos),2)
 def test_photo_invalid_atomic(self):
  self.assertRaises(ValueError,photo_batch.append_batch,self.d.stock,self.d.photos,['A','MISSING'],[PNG+b'a',PNG+b'b'],True);self.assertFalse(self.d.catalog.get('A').photos);self.assertEqual(len(list(self.d.photos.iterdir())),1)
 def test_photo_duplicate(self):self.assertRaises(ValueError,photo_batch.append_batch,self.d.stock,self.d.photos,['A','B'],[PNG+b'a']*2,True)
 def test_photo_existing_owner(self):self.assertRaises(ValueError,photo_batch.append_batch,self.d.stock,self.d.photos,['A'],[PNG],True)
 def test_photo_no_consent(self):self.assertRaises(ValueError,photo_batch.append_batch,self.d.stock,self.d.photos,['A'],[PNG+b'a'],False)
 def test_photo_mismatch(self):self.assertRaises(ValueError,photo_batch.append_batch,self.d.stock,self.d.photos,['A','B'],[PNG+b'a'],True)
 def test_queue_stage(self):
  self.assertEqual(review_queue.queue(self.d.stock,self.d.photos)['counts']['photos'],2);photo_batch.append_batch(self.d.stock,self.d.photos,['A'],[PNG+b'a'],True);r=review_queue.queue(self.d.stock,self.d.photos,stage='review');self.assertEqual([x['sku'] for x in r['rows']],['A'])
 def test_queue_corrupt(self):
  photo_batch.append_batch(self.d.stock,self.d.photos,['A'],[PNG+b'a'],True);Path(self.d.catalog.get('A').photos[0]).write_bytes(b'bad');self.assertEqual(review_queue.queue(self.d.stock,self.d.photos)['counts']['photos'],2)
 def test_queue_lot(self):self.assertEqual(review_queue.queue(self.d.stock,self.d.photos,lot='MISSING')['total'],0)
 def test_queue_pagination(self):
  ids=['P'+str(i) for i in range(50)];self.d.catalog.add_many([replace(self.a,sku=s) for s in ids]);self.d.stock.receive('OTHER','fixture','2026-12-01','1','0','0',ids);r=review_queue.queue(self.d.stock,self.d.photos,lot='OTHER',page=2);self.assertEqual(len(r['rows']),25);self.assertEqual(r['pages'],2)
 def test_ui_routes(self):
  self.assertIn('Kolejka fizycznych',self.ui.page('/queue').decode());self.assertIn('Dodaj zdjęcia wielu',self.ui.page('/catalog').decode());self.assertIn('Odzyskanie kosztu',self.ui.page('/prices').decode())
 def test_ui_actions(self):
  self.assertEqual(self.ui.action('photo-batch',{'mapping':['a.png;A'],'_upload_names':['a.png'],'confirmed':['yes']},[PNG+b'a'])[0],'/queue');self.assertEqual(self.ui.action('suggest-model',{'sku':['A'],'casting':[self.ref.casting]},[])[0],'/catalog')

class Partial(unittest.TestCase):
 def costs(self):return Costs('300','40','0','10','0','0.50','0','300')
 def test_partial(self):
  r=partial_profit.forecast(self.costs(),200,[0,100,200],'5',90);self.assertEqual([str(x['cash_result_before_tax_eur']) for x in r['scenarios']],['-340.00','60.00','460.00']);self.assertEqual(r['break_even_units'],85);self.assertEqual(r['target_units'],160)
 def test_partial_unreachable(self):self.assertIsNone(partial_profit.forecast(self.costs(),200,[200],'0',90)['break_even_units'])
 def test_partial_invalid(self):self.assertRaises(ValueError,partial_profit.forecast,self.costs(),200,[201],'5',90)
 def test_partial_no_residual(self):self.assertEqual(partial_profit.forecast(self.costs(),200,[1],'5',90)['unsold_value_assumed_eur'],0)
 def test_smoke(self):
  r=acceptance.probe();self.assertTrue(r['http_smoke_pass']);self.assertFalse(r['physical_m1_acceptance']);self.assertFalse(r['ebay_access'])

class HTTPBatch(unittest.TestCase):
 def test_named_multipart(self):
  import threading,re,uuid
  from urllib.request import Request,urlopen
  from app.ui import LocalServer
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp);d=Data(root/'catalog.sqlite3',root/'photos')
   try:
    for sku in ('A','B'):add_car(d.catalog,d.photos,dict(VALUES,sku=sku),[],False)
    d.stock.receive('LOT','fixture','2026-12-01','10','0','0',['A','B'])
   finally:d.close()
   with LocalServer(root/'catalog.sqlite3',root/'photos') as server:
    thread=threading.Thread(target=server.serve_forever);thread.start()
    try:
     with urlopen(server.url+'/catalog',timeout=5) as r:token=re.search(r'name="csrf" value="([^"]+)"',r.read().decode()).group(1)
     b='test'+uuid.uuid4().hex;data=b''
     for k,v in {'csrf':token,'mapping':'a.png;A\nb.png;B','confirmed':'yes'}.items():data+=f'--{b}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode()
     for name,payload in [('b.png',PNG+b'b'),('a.png',PNG+b'a')]:data+=f'--{b}\r\nContent-Disposition: form-data; name="photo"; filename="{name}"\r\nContent-Type: image/png\r\n\r\n'.encode()+payload+b'\r\n'
     data+=f'--{b}--\r\n'.encode()
     with urlopen(Request(server.url+'/photo-batch',data=data,headers={'Content-Type':f'multipart/form-data; boundary={b}','Origin':server.url}),timeout=5) as r:self.assertIn('/queue?',r.geturl());self.assertIn('Dodano 2 zdjęć',r.read().decode())
    finally:server.shutdown();thread.join()
   d=Data(root/'catalog.sqlite3',root/'photos')
   try:self.assertEqual(Path(d.catalog.get('A').photos[0]).read_bytes(),PNG+b'a');self.assertEqual(Path(d.catalog.get('B').photos[0]).read_bytes(),PNG+b'b')
   finally:d.close()
