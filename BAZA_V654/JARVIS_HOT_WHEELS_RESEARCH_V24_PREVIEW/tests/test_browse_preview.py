import json,tempfile,unittest,threading,re
from pathlib import Path
from urllib.parse import parse_qs,urlsplit,urlencode
from urllib.request import Request,urlopen
from app import browse_preview as b
from app.ui import Data,UI,LocalServer

T='2026-12-07T12:00:00+01:00'; T2='2026-12-07T13:00:00+01:00'
def row(i='100000000001',price='300.00',variant='0',**kwargs):
    v={'itemId':f'v1|{i}|{variant}','title':'TEST Hot Wheels Sammlung','itemWebUrl':f'https://www.ebay.de/itm/{i}?tracking=1','itemLocation':{'country':'DE'},'listingMarketplaceId':'EBAY_DE','buyingOptions':['FIXED_PRICE'],'price':{'value':price,'currency':'EUR'},'shippingOptions':[{'shippingCostType':'FIXED_PRICE','shippingCost':{'value':'10','currency':'EUR'}}]};v.update(kwargs);return v
def payload(*rows):return json.dumps({'total':len(rows),'itemSummaries':rows})
class Browse(unittest.TestCase):
    def setUp(self):self.spec=b.request_spec('Hot Wheels Sammlung','400')
    def snap(self,*rows,t=T):return b.snapshot(payload(*rows),b.request_spec('Hot Wheels Sammlung','400','both'),t)
    def test_request(self):
        q=parse_qs(urlsplit(self.spec['url']).query);self.assertEqual(q['q'],['Hot Wheels Sammlung']);self.assertIn('priceCurrency:EUR',q['filter'][0]);self.assertEqual(self.spec['headers']['X-EBAY-C-MARKETPLACE-ID'],'EBAY_DE');self.assertNotIn('Authorization',self.spec['headers']);self.assertEqual(self.spec['execution'],'DISABLED')
    def test_request_page(self):self.assertRaises(ValueError,b.request_spec,'HW','', 'fixed',50,1)
    def test_request_invalid_mode(self):self.assertRaises(ValueError,b.request_spec,'HW','','bad')
    def test_request_bad_cap(self):self.assertRaises(ValueError,b.request_spec,'HW','-1')
    def test_normal(self):
        o=self.snap(row()).offers[0];self.assertEqual(o.asking,'300.00');self.assertEqual(o.shipping,'10.00');self.assertEqual(o.total(),'310.00');self.assertNotIn('tracking',o.url)
    def test_auction(self):
        o=self.snap(row(buyingOptions=['AUCTION'],currentBidPrice={'value':'42','currency':'EUR'})).offers[0];self.assertIsNone(o.asking);self.assertEqual(o.bid,'42.00');self.assertIsNone(o.total())
    def test_mixed(self):self.assertEqual(self.snap(row(buyingOptions=['FIXED_PRICE','AUCTION'])).offers[0].kind,'mixed')
    def test_missing_shipping(self):self.assertIsNone(self.snap(row(shippingOptions=[])).offers[0].shipping)
    def test_multiple_shipping(self):
        r=row();r['shippingOptions']*=2;self.assertIsNone(self.snap(r).offers[0].shipping)
    def test_bad_currency(self):self.assertEqual(len(self.snap(row(price={'value':'4','currency':'USD'})).rejected),1)
    def test_bad_country(self):self.assertEqual(len(self.snap(row(itemLocation={'country':'AT'})).rejected),1)
    def test_bad_link(self):self.assertFalse(self.snap(row(itemWebUrl='https://evil.example/itm/100000000001')).offers)
    def test_mismatch_id(self):self.assertFalse(self.snap(row(itemWebUrl='https://www.ebay.de/itm/333')).offers)
    def test_variants(self):
        s=self.snap(row(variant='1'),row(variant='2'));self.assertEqual(len(s.offers),2);self.assertIn('var=1',s.offers[0].url)
    def test_duplicate(self):
        s=self.snap(row(),row());self.assertEqual(len(s.rejected),1);self.assertFalse(s.offers)
    def test_wrong_offset(self):self.assertRaises(ValueError,b.snapshot,json.dumps({'total':1,'offset':50,'itemSummaries':[row()]}),self.spec,T)
    def test_wrong_format(self):self.assertFalse(b.snapshot(payload(row(buyingOptions=['AUCTION'])),self.spec,T).offers)
    def test_limit(self):self.assertRaises(ValueError,b.snapshot,payload(row(),row('100000000002')),b.request_spec('HW',limit=1),T)
    def test_api_error(self):self.assertRaises(ValueError,b.snapshot,'{"errors":[{}],"total":0}',self.spec,T)
    def test_duplicate_json_key(self):self.assertRaises(ValueError,b.snapshot,'{"total":0,"total":1}',self.spec,T)
    def test_timestamp(self):self.assertRaises(ValueError,b.snapshot,payload(row()),self.spec,'2026-12-07T12:00:00')
    def test_empty(self):self.assertEqual(self.snap().offers,())
    def test_changes(self):
        a=self.snap(row(),row('100000000002'));n=self.snap(row(price='280'),row('100000000003'),t=T2);r=b.changes(a,n);self.assertEqual(r['asking_price_changes'][0]['delta_eur'],'-20.00');self.assertEqual(r['absent_from_page'],['v1|100000000002|0']);self.assertFalse(r['sale_inference'])
    def test_changes_order(self):self.assertRaises(ValueError,b.changes,self.snap(row()),self.snap(row()))
    def test_changes_source(self):self.assertRaises(ValueError,b.changes,self.snap(row()),b.snapshot(payload(row()),b.request_spec('Hot Wheels Sammlung','400','both'),T2,'authorized_unverified'))
    def test_changes_query(self):self.assertRaises(ValueError,b.changes,self.snap(row()),b.snapshot(payload(row()),b.request_spec('other'),T2))
    def test_forecast(self):
        r=b.lot_preview(self.snap(row()).offers[0],200,'40','5','10','.50','0','0','0','300',90);self.assertEqual(r['unit_acquisition_eur'],'1.70');self.assertEqual(r['forecast']['break_even_units'],85);self.assertFalse(r['writes_to_inventory'])
    def test_forecast_auction(self):self.assertRaises(ValueError,b.lot_preview,self.snap(row(buyingOptions=['AUCTION'])).offers[0],200,'40','5','10','.50','0','0','0','300',90)
    def test_ui_preview(self):
        with tempfile.TemporaryDirectory() as t:
            d=Data(Path(t)/'db',Path(t)/'photos');u=UI(d,'token')
            try:
                fields={k:[v] for k,v in dict(query='Hot Wheels Sammlung',maximum='400',mode='fixed',limit='50',offset='0',observed_at=T,source='synthetic',payload=payload(row(title='<script>alert(1)</script>'))).items()};r=u.action('browse-compare',fields,[]);self.assertIn('&lt;script&gt;',r[2]);self.assertNotIn('<script>',r[2]);self.assertNotIn('href="https://www.ebay.de/itm',r[2]);self.assertEqual(d.opportunities.all(),[]);self.assertEqual(d.comps.all(),[])
            finally:d.close()
    def test_http(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t)
            with LocalServer(root/'db',root/'photos') as server:
                th=threading.Thread(target=server.serve_forever);th.start()
                try:
                    with urlopen(server.url+'/browse-preview',timeout=5) as r:token=re.search(r'name="csrf" value="([^"]+)"',r.read().decode()).group(1)
                    fields=dict(csrf=token,query='Hot Wheels Sammlung',maximum='400',mode='fixed',limit='50',offset='0',observed_at=T,source='synthetic',payload=payload(row()))
                    with urlopen(Request(server.url+'/browse-compare',data=urlencode(fields).encode(),headers={'Origin':server.url}),timeout=5) as r:self.assertIn('300.00',r.read().decode())
                    fields.update(item_id='v1|100000000001|0',quantity='200',inbound='40',gross='5',days='90',fee_percent='10',packing_per_order='.50',other='0',fee_fixed_per_order='0',outbound_per_order='0',target_profit='300',confirmed='yes')
                    with urlopen(Request(server.url+'/browse-lot',data=urlencode(fields).encode(),headers={'Origin':server.url}),timeout=5) as r:self.assertIn('break_even_units',r.read().decode())
                finally:server.shutdown();th.join()
