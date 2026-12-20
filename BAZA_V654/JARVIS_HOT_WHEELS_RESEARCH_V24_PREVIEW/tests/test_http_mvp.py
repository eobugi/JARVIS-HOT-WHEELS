"""Loopback HTTP integration, synthetic fixtures, no external traffic."""
import unittest,tempfile,threading,re,json,uuid
from pathlib import Path
from urllib.request import Request,urlopen
from urllib.error import HTTPError
from urllib.parse import urlencode
from app.ui import LocalServer
from test_mvp import PNG,VALUES
class HTTPMVP(unittest.TestCase):
 def setUp(self):
  self.t=tempfile.TemporaryDirectory();self.root=Path(self.t.name);self.server=LocalServer(self.root/'catalog.sqlite3',self.root/'photos');self.th=threading.Thread(target=self.server.serve_forever);self.th.start();self.url=self.server.url;self.token=re.search(r'name="csrf" value="([^"]+)"',self.get('/catalog')).group(1)
 def tearDown(self):self.server.shutdown();self.server.server_close();self.th.join();self.t.cleanup()
 def get(self,path):
  with urlopen(self.url+path,timeout=5) as r:return r.read().decode()
 def post(self,path,values):
  data=urlencode({'csrf':self.token,**values},doseq=True).encode();req=Request(self.url+path,data=data,headers={'Content-Type':'application/x-www-form-urlencoded','Origin':self.url});
  with urlopen(req,timeout=5) as r:return r.read(),r.geturl(),r.headers
 def upload(self,values):
  boundary='test'+uuid.uuid4().hex;data=b''
  for k,v in {'csrf':self.token,**values}.items():data+=f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode()
  data+=f'--{boundary}\r\nContent-Disposition: form-data; name="photo"; filename="test.png"\r\nContent-Type: image/png\r\n\r\n'.encode()+PNG+f'\r\n--{boundary}--\r\n'.encode()
  with urlopen(Request(self.url+'/add-car',data=data,headers={'Content-Type':f'multipart/form-data; boundary={boundary}','Origin':self.url}),timeout=5) as r:return r.read().decode(),r.geturl()
 def test_all_pages_and_headers(self):
  from app.ui import NAV
  for path in NAV:
   with urlopen(self.url+path,timeout=5) as r:self.assertEqual(r.status,200);self.assertEqual(r.headers['X-Frame-Options'],'DENY');self.assertIn(b'JARVIS',r.read())
 def test_bad_origin(self):
  req=Request(self.url+'/receive',data=b'csrf=invalid',headers={'Origin':'https://evil.example','Content-Type':'application/x-www-form-urlencoded'});
  with self.assertRaises(HTTPError) as e:urlopen(req,timeout=5)
  self.assertEqual(e.exception.code,403)
 def test_bad_host(self):
  with self.assertRaises(HTTPError) as e:urlopen(Request(self.url,headers={'Host':'evil.example'}),timeout=5)
  self.assertEqual(e.exception.code,403)
 def test_bad_csrf(self):
  with self.assertRaises(HTTPError) as e:self.post('/receive',{'csrf':'invalid'})
  self.assertEqual(e.exception.code,403)
 def test_get_never_posts(self):
  with self.assertRaises(HTTPError) as e:self.get('/receive?sku=SKU1')
  self.assertEqual(e.exception.code,404)
 def test_real_http_workflow(self):
  body,location=self.upload({**VALUES,'confirmed':'yes'});self.assertIn('Dodano SKU1',body);self.assertIn('/catalog?message=',location);photo=re.search(r'src="(/photo/[^"\s]+)"',body).group(1)
  with urlopen(self.url+photo,timeout=5) as r:self.assertEqual(r.read(),PNG);self.assertEqual(r.headers['Content-Type'],'image/png')
  body,_,_=self.post('/receive',dict(lot_id='LOT',source='synthetic',purchased_on='2026-12-01',purchase='3',inbound='1',other='0',skus=['SKU1']));self.assertIn(b'4.00',body)
  self.post('/comp',dict(record_id='C1',sku='SKU1',kind='active',evidence='manual_listing',item_price='10',shipping='2',event_date='2026-12-02',source_url='https://www.ebay.de/itm/TEST01',source_note='synthetic fixture only',confirmed='yes'))
  body,_,_=self.post('/compare',dict(sku='SKU1',as_of='2026-12-07'));self.assertIn(b'10.00',body)
  self.post('/batch',{'skus':['SKU1'],'price_SKU1':'10','source_SKU1':'synthetic','note_SKU1':'Fiktiver Testzustand','review_SKU1':'yes'})
  body,_,headers=self.post('/export',dict(skus=['SKU1']));self.assertFalse(json.loads(body)['publish_permitted']);self.assertIn('attachment',headers['Content-Disposition'])
  self.post('/listed',dict(sku='SKU1',listing_id='LIST',listed_on='2026-12-02',confirmed='yes'))
  body,_,_=self.post('/sale',dict(line_id='LINE',sku='SKU1',sold_on='2026-12-03',source='synthetic',item_revenue='10',buyer_shipping='2',fees='1',shipping='2',packing='0.50',other='0',confirmed='yes'));self.assertIn(b'4.50 EUR',body)
  self.post('/adjust',dict(adjustment_id='REF',line_id='LINE',event_on='2026-12-04',source='synthetic',refund='12',fee_credit='1',other='0',confirmed='yes'))
  body,_,_=self.post('/return',dict(event_id='EV',line_id='LINE',new_sku='RETURN1',event_on='2026-12-04',source='synthetic',confirmed='yes'));self.assertIn(b'-2.50 EUR',body);self.assertIn('RETURN1',self.get('/stock'))
if __name__=='__main__':unittest.main()
