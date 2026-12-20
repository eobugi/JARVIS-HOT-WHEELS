import json, unittest, io, contextlib, os
from unittest.mock import patch
from app import browse_live as b, browse_cli as cli

def row(i=1,price='25',title='Hot Wheels Konvolut 20 Stück',shipping='5'):
    return {'itemId':f'v1|{i}|0','title':title,'itemWebUrl':f'https://www.ebay.de/itm/{i}','itemLocation':{'country':'DE'},'listingMarketplaceId':'EBAY_DE','buyingOptions':['FIXED_PRICE'],'price':{'value':price,'currency':'EUR'},'shippingOptions':[] if shipping is None else [{'shippingCostType':'FIXED','shippingCost':{'value':shipping,'currency':'EUR'}}]}
def body(*rows):return json.dumps({'total':len(rows),'itemSummaries':rows}).encode()
class V7(unittest.TestCase):
    def fetch(self,transport,**kw):
        return b.fetch('Hot Wheels Sammlung',token='v^1.1#TEST',environment='sandbox',approved=True,transport=transport,**kw)
    def batch(self,*payloads):
        it=iter(payloads);req=b.plan('premium')[:len(payloads)]
        return b.collect(req,token='test-token',environment='sandbox',approved=True,transport=lambda *_:next(it))
    def test_plan(self):
        p=b.plan('all','200','OVP',25,2);self.assertEqual(len(p),12);self.assertEqual(p[1]['offset'],25)
    def test_budget(self):
        with self.assertRaises(ValueError):b.plan('all',pages=3)
    def test_approval(self):
        with self.assertRaises(b.BrowseError):b.fetch('HW',token='test-token',environment='production',transport=lambda *_:self.fail('network'))
    def test_sandbox_host(self):
        def transport(url,headers):
            self.assertTrue(url.startswith('https://api.sandbox.ebay.com/'));self.assertEqual(headers['Authorization'],'Bearer v^1.1#TEST');return body(row())
        self.assertEqual(self.fetch(transport).source,'synthetic')
    def test_production_host(self):
        def transport(url,headers):self.assertTrue(url.startswith('https://api.ebay.com/'));return body(row())
        self.assertEqual(b.fetch('HW',token='test-token',environment='production',approved=True,transport=transport).source,'authorized_unverified')
    def test_bad_token(self):
        with self.assertRaises(b.BrowseError):b.fetch('HW',token='bad\nheader',environment='sandbox',approved=True,transport=lambda *_:self.fail('network'))
    def test_limit(self):
        with self.assertRaises(b.BrowseError):self.fetch(lambda *_:b'a'*(b.MAX_BYTES+1))
    def test_no_secret_error(self):
        def transport(*_):raise RuntimeError('secret token')
        with self.assertRaisesRegex(b.BrowseError,'bez szczegółów'):self.fetch(transport)
    def test_no_redirect(self):self.assertIsNone(b.NoRedirect().redirect_request(None,None,None,None,None,None))
    def test_stop_after_error(self):
        calls=[]
        def transport(*_):
            calls.append(1)
            if len(calls)==2:raise b.BrowseError('429: limit; zatrzymano')
            return body(row())
        res=b.collect(b.plan('premium'),token='test-token',environment='sandbox',approved=True,transport=transport);self.assertEqual(len(calls),2);self.assertFalse(res['all_planned_calls_completed']);self.assertEqual(len(res['pages']),1)
    def test_duplicate_requests_before_network(self):
        req=b.plan('premium')[0]
        with self.assertRaises(ValueError):b.collect([req,req],token='test-token',environment='sandbox',approved=True,transport=lambda *_:self.fail('network'))
    def test_dedup_and_cost(self):
        result=b.review(self.batch(body(row()),body(row())))
        self.assertEqual(len(result['rows']),1);r=result['rows'][0];self.assertEqual(r['matched_queries'],2);self.assertEqual(r['unit_cost_hint_eur'],'1.50');self.assertTrue(r['review_first']);self.assertIsNone(r['sold_price_eur'])
    def test_conflict(self):
        r=b.review(self.batch(body(row()),body(row(price='35'))))['rows'][0];self.assertFalse(r['review_first']);self.assertIsNone(r['unit_cost_hint_eur'])
    def test_unknown_shipping_and_qty(self):
        r=b.review(self.batch(body(row(shipping=None),row(2,title='Hot Wheels Auswahl 20 Stück'))))['rows'];self.assertTrue(all(not x['review_first'] and x['unit_cost_hint_eur'] is None for x in r))
    def test_over_budget(self):self.assertFalse(b.review(self.batch(body(row(price='60'))))['rows'][0]['review_first'])
    def test_cli_default_offline(self):
        with patch.object(b,'collect',side_effect=AssertionError('network')),contextlib.redirect_stdout(io.StringIO()) as out:self.assertEqual(cli.main([]),0)
        self.assertFalse(json.loads(out.getvalue())['network'])
    def test_cli_requires_approval(self):
        with patch.object(b,'collect',side_effect=AssertionError('network')),contextlib.redirect_stderr(io.StringIO()):self.assertEqual(cli.main(['--execute']),2)
    def test_cli_no_token(self):
        with patch.dict(os.environ,{},clear=True),patch.object(b,'collect',side_effect=AssertionError('network')),contextlib.redirect_stderr(io.StringIO()):self.assertEqual(cli.main(['--execute','--approved-use']),2)
    def test_sandbox_label(self):
        r=b.review(self.batch(body(row())))
        self.assertEqual(r['page_sources'],['synthetic']);self.assertFalse(r['verified_market_data'])
    def test_plan_ui_http(self):
        import tempfile,threading,re
        from pathlib import Path
        from urllib.request import Request,urlopen
        from urllib.parse import urlencode
        from app.ui import LocalServer
        with tempfile.TemporaryDirectory() as d:
            server=LocalServer(Path(d)/'catalog.sqlite3',Path(d)/'photos');th=threading.Thread(target=server.serve_forever);th.start()
            try:
                with urlopen(server.url+'/browse-preview',timeout=5) as resp:html=resp.read().decode()
                csrf=re.search(r'name="csrf" value="([^"]+)"',html).group(1)
                data=urlencode(dict(csrf=csrf,profile='all',maximum='200',extra='OVP',limit='25',pages='2')).encode()
                with patch.object(b,'_get',side_effect=AssertionError('network')):
                    with urlopen(Request(server.url+'/browse-plan',data=data,headers={'Content-Type':'application/x-www-form-urlencoded','Origin':server.url}),timeout=5) as resp:html=resp.read().decode()
                self.assertIn('Plan bez wysyłania zapytań',html);self.assertIn('Hot Wheels Sammlung OVP',html)
            finally:server.shutdown();server.server_close();th.join()
if __name__=='__main__':unittest.main()
