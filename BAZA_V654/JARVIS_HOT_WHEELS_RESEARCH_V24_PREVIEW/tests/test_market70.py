import unittest,tempfile,json,csv,io,threading,re
from pathlib import Path
from urllib.request import build_opener,ProxyHandler,Request
from urllib.parse import urlencode
from app import browser_capture,watch_diff,purchase_ceiling,pair_review,research_sheet
from app.ui import Data,UI,LocalServer,NAV
from app.catalog import Car
ROOT=Path(__file__).resolve().parents[1]/'examples'/'real_photos'
DAY='2026-12-07'; OLD='2026-12-06'; URL='https://www.ebay.de/itm/266591231438'

def tsv(*rows):
 b=io.StringIO();w=csv.writer(b,delimiter='\t');w.writerow(browser_capture.HEADER);w.writerows(rows);return b.getvalue()
def row(url=URL,title='Hot Wheels Acura Integra GSR KW FYD03 weiß',kind='fixed',price='5,99',shipping='2,10',day=DAY):return (url,title,kind,price,shipping,day)
class Market70(unittest.TestCase):
 def setUp(self):
  self.t=tempfile.TemporaryDirectory();self.addCleanup(self.t.cleanup);self.p=Path(self.t.name);self.d=Data(self.p/'db',self.p/'photos');self.addCleanup(self.d.close)
  self.c=Car('A','Acura','Acura Integra GSR','Hot Wheels','HW Speed Graphics','2019','FYD03','9/10 KW','white','sealed','new',(),'test','confirmed');self.d.catalog.add_many([self.c])
 def test_capture_link_and_price(self):
  r=browser_capture.parse(tsv(row(url=URL+'?_skw=foo')),DAY,self.c)[0];self.assertEqual(r['url'],URL);self.assertEqual(r['total'],'8.09');self.assertEqual(r['match']['status'],'candidate');self.assertEqual(r['source'],'user_supplied_unverified')
 def test_capture_conflict(self):self.assertRaises(ValueError,browser_capture.parse,tsv(row(),row(price='9')),DAY)
 def test_capture_dedup(self):self.assertEqual(len(browser_capture.parse(tsv(row(),row(url=URL+'?foo=bar')),DAY)),1)
 def test_capture_unknown_shipping(self):self.assertIsNone(browser_capture.parse(tsv(row(shipping='')),DAY)[0]['total'])
 def test_capture_auction(self):self.assertIsNone(browser_capture.parse(tsv(row(kind='auction')),DAY)[0]['total'])
 def test_capture_no_sales(self):self.assertRaises(ValueError,browser_capture.parse,tsv(row(kind='sold')),DAY)
 def test_capture_bad_url(self):self.assertRaises(ValueError,browser_capture.parse,tsv(row(url=URL+'?var=123')),DAY)
 def test_capture_future(self):self.assertRaises(ValueError,browser_capture.parse,tsv(row()),OLD)
 def test_capture_bad_variant(self):self.assertEqual(browser_capture.parse(tsv(row(title='Ford Escort FYD03')),DAY,self.c)[0]['match']['status'],'reject')
 def test_diff_lower(self):
  r=watch_diff.compare(tsv(row(price='9',day=OLD)),tsv(row()),OLD,DAY)[0];self.assertEqual(r['state'],'lower_total');self.assertEqual(r['delta'],'-3.01');self.assertFalse(r['sold_inferred'])
 def test_diff_absent(self):
  r=watch_diff.compare(tsv(row(day=OLD)),tsv(row(url='https://www.ebay.de/itm/123456789012')),OLD,DAY);self.assertEqual({x['state'] for x in r},{'newly_observed','not_in_new_sample'});self.assertTrue(all(not x['sold_inferred'] for x in r))
 def test_diff_title_changed(self):self.assertEqual(watch_diff.compare(tsv(row(day=OLD)),tsv(row(title='other')),OLD,DAY)[0]['state'],'review_changed_identity')
 def test_diff_date(self):self.assertRaises(ValueError,watch_diff.compare,tsv(row()),tsv(row()),OLD,DAY)
 def plan(self,sold=100):return purchase_ceiling.plan(200,sold,'5','300','40','20','0','10','0','0.50','0','0',90)
 def test_buy(self):
  a,b=self.plan();self.assertEqual(a['profit_eur'],'60.00');self.assertEqual(b['profit_eur'],'80.00');self.assertEqual(b['max_purchase_eur'],'380.00');self.assertEqual(b['unsold'],100)
 def test_buy_zero(self):self.assertEqual(self.plan(0)[0]['profit_eur'],'-340.00')
 def test_buy_excess(self):self.assertRaises(ValueError,self.plan,201)
 def photos(self):return [('front.webp',(ROOT/'photo_01.webp').read_bytes()),('back.webp',(ROOT/'photo_02.webp').read_bytes())]
 def test_pair_packet(self):
  r=pair_review.prepare('{"front.webp":"back.webp"}',self.photos());self.assertEqual(len(r['pairs']),1);self.assertFalse(r['identity_confirmed']);self.assertNotEqual(r['pairs'][0]['front_sha256'],r['pairs'][0]['back_sha256']);self.assertEqual(len(self.d.catalog.all()),1)
 def test_pair_candidates(self):
  r=pair_review.prepare('{"front.webp":"back.webp"}',self.photos());x=pair_review.read_codes(r,'{"back.webp":"FYD03 HCV77 12345"}')[0];self.assertEqual(x['rear_codes'],['FYD03','HCV77']);self.assertFalse(x['confirmed'])
 def test_pair_missing(self):self.assertRaises(ValueError,pair_review.prepare,'{}',self.photos())
 def test_pair_duplicate(self):
  a,b=self.photos();self.assertRaises(ValueError,pair_review.prepare,'{"front.webp":"back.webp"}',[a,(b[0],a[1])])
 def test_sheet(self):
  r=list(csv.DictReader(io.StringIO(research_sheet.build(self.d.catalog,self.d.comps,['A'],DAY).decode('utf-8-sig')),delimiter=';'))[0];self.assertEqual(r['SKU'],'A');self.assertEqual(r['Brakujące dowody'],'3');self.assertIn('ebay.de',r['Aktywne oferty URL'])
 def test_sheet_formula(self):self.assertEqual(research_sheet.spreadsheet_safe(' =HYPERLINK(1)'),"' =HYPERLINK(1)")
 def test_sheet_duplicate(self):self.assertRaises(ValueError,research_sheet.build,self.d.catalog,self.d.comps,['A','A'],DAY)
 def test_ui_capture(self):
  p,m,h=UI(self.d,'csrf').action('capture-market',{'rows':[tsv(row())],'as_of':[DAY],'sku':['A']},[]);self.assertEqual(p,'/buying-desk');self.assertIn('8.09',h);self.assertEqual(len(self.d.catalog.all()),1)
 def test_http_new_route(self):
  with LocalServer(self.p/'db',self.p/'photos') as server:
   t=threading.Thread(target=server.serve_forever);t.start();o=build_opener(ProxyHandler({}))
   try:
    for path in NAV:
     with o.open(server.url+path,timeout=5) as r:self.assertEqual(r.status,200)
    with o.open(server.url+'/buying-desk') as r:token=re.search(r'name="csrf" value="([^"]+)"',r.read().decode()).group(1)
    with o.open(Request(server.url+'/capture-sheet',data=urlencode({'csrf':token,'skus':'A','as_of':DAY}).encode(),headers={'Origin':server.url,'Sec-Fetch-Site':'same-origin'})) as r:self.assertIn('jarvis-research.csv',r.headers['Content-Disposition']);self.assertIn('Acura',r.read().decode('utf-8-sig'))
   finally:server.shutdown();t.join()
