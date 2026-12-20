import json, tempfile, unittest, subprocess, sys, urllib.parse
from pathlib import Path
from jarvis_hw import delivery_queue_v125 as q, delivery_worker_v126 as w, pushover_v127 as p, ebay_browse_v128 as e, auction_state_v122 as j
from test_v120_124 import packet,PROFILE,CAP,CAP2,NOW,NOW2,ROW,row
ENV={'JARVIS_PUSHOVER_TOKEN':'t'*30,'JARVIS_PUSHOVER_USER':'u'*30,'JARVIS_PUSHOVER_DEVICE':'testiphone','JARVIS_EBAY_ACCESS_TOKEN':'testebay'}
class Base(unittest.TestCase):
    def setUp(self):
        self.t=tempfile.TemporaryDirectory();self.j=Path(self.t.name)/'j.db';self.q=Path(self.t.name)/'q.db';j.ingest(self.j,packet(),PROFILE,NOW);q.sync(self.q,self.j,NOW);self.id=q.rows(self.q)[0]['id']
    def tearDown(self):self.t.cleanup()
class V125(Base):
    def test_sync(self):self.assertEqual(q.sync(self.q,self.j,NOW),0);self.assertEqual(len(q.rows(self.q)),1)
    def test_claim_once(self):self.assertTrue(q.claim(self.q,self.id,NOW));self.assertFalse(q.claim(self.q,self.id,NOW))
    def test_crash_no_resend(self):q.claim(self.q,self.id,NOW);self.assertFalse(q.claim(self.q,self.id,NOW2));self.assertEqual(q.rows(self.q)[0]['state'],'sending')
    def test_accepted_not_ack(self):q.claim(self.q,self.id,NOW);q.finish(self.q,self.id,NOW,'accepted',provider_id='r');self.assertEqual(q.rows(self.q)[0]['state'],'accepted');q.acknowledge(self.q,self.id,NOW,'r');self.assertEqual(q.rows(self.q)[0]['state'],'acknowledged')
    def test_bad_receipt(self):q.claim(self.q,self.id,NOW);q.finish(self.q,self.id,NOW,'accepted',provider_id='r');self.assertRaises(ValueError,q.acknowledge,self.q,self.id,NOW,'other')
    def test_invalid_finish(self):self.assertRaises(ValueError,q.finish,self.q,self.id,NOW,'failed')
    def test_future_sync(self):self.assertRaises(ValueError,q.sync,self.q,self.j,CAP)
class V126(Base):
    def run_worker(self,f,now=NOW):return w.dispatch(self.q,self.j,now,f,allow_synthetic=True)
    def test_synthetic_guard(self):self.assertRaises(ValueError,w.dispatch,self.q,self.j,NOW,lambda _:None)
    def test_accepted(self):self.assertEqual(self.run_worker(lambda _:dict(state='accepted',provider_id='r')),['accepted']);self.assertEqual(self.run_worker(lambda _:self.fail()),[])
    def test_unknown(self):self.assertEqual(self.run_worker(lambda _:1/0),['unknown']);self.assertEqual(self.run_worker(lambda _:self.fail()),[])
    def test_retry(self):self.assertEqual(self.run_worker(lambda _:dict(state='rejected_retry',retry_after=10)),['retry']);self.assertEqual(self.run_worker(lambda _:self.fail()),[]);self.assertEqual(self.run_worker(lambda _:dict(state='accepted',provider_id='r'),'2026-12-11T09:00:11+01:00'),['accepted'])
    def test_stale(self):self.assertEqual(self.run_worker(lambda _:self.fail(),NOW2),[])
    def test_ineligible(self):j.ingest(self.j,packet(CAP2,[row(bid_cents='100000')]),PROFILE,NOW2);self.assertEqual(self.run_worker(lambda _:self.fail(),NOW2),['expired'])
    def test_urgent_supersedes(self):j.ingest(self.j,packet(CAP2),PROFILE,NOW2);q.sync(self.q,self.j,NOW2);self.assertEqual(self.run_worker(lambda _:dict(state='accepted',provider_id='r'),NOW2),['accepted','expired'])
    def test_retry_limit(self):self.assertEqual(w.dispatch(self.q,self.j,NOW,lambda _:dict(state='rejected_retry'),allow_synthetic=True,max_attempts=1),['failed'])
class V127(unittest.TestCase):
    def send(self,priority='normal',reply=None,remaining=60):
        def request(req):
            if req.full_url==p.VALIDATE:return 200,b'{"status":1,"devices":["testiphone"]}',{}
            self.assertEqual(req.full_url,p.URL);self.assertEqual(req.method,'POST');d=urllib.parse.parse_qs(req.data.decode());self.assertEqual(d['token'],['t'*30]);self.assertEqual(d['priority'],['2' if priority=='urgent' else '0']);
            if priority=='urgent':self.assertEqual(d['retry'],['30']);self.assertEqual(d['expire'],[str(min(remaining,120))])
            return reply or (200,b'{"status":1,"receipt":"rrrrrrrrrrrrrrrrrrrrrrrrrrrrrr","request":"q"}',{})
        return p.send('TEST',priority,authorized=True,request=request,env=ENV,remaining=remaining,monotonic=lambda:0)
    def test_normal(self):self.assertEqual(self.send()['provider_id'],'q')
    def test_urgent(self):self.assertEqual(self.send('urgent')['provider_id'],'r'*30)
    def test_guard(self):self.assertRaises(ValueError,p.send,'TEST','normal',env=ENV)
    def test_credentials(self):self.assertRaises(ValueError,p.send,'TEST','normal',authorized=True,env={})
    def test_short_expiry(self):self.assertRaises(ValueError,self.send,'urgent',remaining=20)
    def test_ambiguous(self):self.assertEqual(self.send(reply=(500,b'error',{}))['state'],'unknown')
    def test_rate_limit(self):self.assertEqual(self.send(reply=(429,b'error',{}))['state'],'failed')
    def test_receipt(self):self.assertEqual(p.receipt_status('r'*30,authorized=True,env=ENV,request=lambda req:(200,b'{"status":1,"acknowledged":1,"expired":0}',{}))['state'],'acknowledged')
    def test_wrong_device(self):
        calls=[]
        def req(r):calls.append(r.full_url);return 200,b'{"status":1,"devices":["other"]}',{}
        self.assertEqual(p.send('TEST','normal',authorized=True,request=req,env=ENV)['state'],'failed');self.assertEqual(calls,[p.VALIDATE])
    def test_receipt_path(self):self.assertRaises(ValueError,p.receipt_status,'../x',authorized=True,env=ENV)
class V128(unittest.TestCase):
    item={'itemId':'v1|123456789012|0','title':'Hot Wheels Sammlung','buyingOptions':['AUCTION'],'currentBidPrice':{'value':'40.01','currency':'EUR'},'shippingOptions':[{'shippingCost':{'value':'5.00','currency':'EUR'}}],'itemEndDate':'2026-12-11T08:10:00.000Z'}
    def test_parse(self):
        r=e.parse({'itemSummaries':[self.item]})['rows'][0];self.assertEqual(r['bid_cents'],4001);self.assertEqual(r['shipping_cents'],500);self.assertIsNone(r['declared_quantity']);self.assertEqual(r['status'],'unknown')
    def test_no_current_bid_fallback(self):self.assertIsNone(e.parse({'itemSummaries':[dict(self.item,currentBidPrice=None,price={'value':'1','currency':'EUR'})]})['rows'][0]['bid_cents'])
    def test_multiple_shipping(self):self.assertIsNone(e.parse({'itemSummaries':[dict(self.item,shippingOptions=[{},{}])]})['rows'][0]['shipping_cents'])
    def test_guard(self):self.assertRaises(ValueError,e.probe,'Hot Wheels',env=ENV)
    def test_request(self):
        def req(r):
            self.assertEqual(r.method,'GET');self.assertEqual(r.get_header('X-ebay-c-marketplace-id'),'EBAY_DE');self.assertIn('buyingOptions%3A%7BAUCTION%7D',r.full_url);return 200,json.dumps({'itemSummaries':[self.item]}).encode(),{}
        self.assertEqual(e.probe('Hot Wheels',authorized=True,env=ENV,request=req)['state'],'received')
    def test_denied(self):self.assertEqual(e.probe('Hot Wheels',authorized=True,env=ENV,request=lambda _:(403,b'private',{})),{'state':'unavailable','http_status':403})
    def test_duplicate(self):self.assertRaises(ValueError,e.parse,{'itemSummaries':[self.item,self.item]})
    def test_money(self):self.assertIsNone(e.money({'currency':'USD','value':'3.00'}));self.assertIsNone(e.money({'currency':'EUR','value':'NaN'}))
class V129(unittest.TestCase):
    def call(self,*args):return subprocess.run([sys.executable,'-m','jarvis_hw.alarm_acceptance_v129',*args],capture_output=True,text=True)
    def test_demo(self):r=self.call('demo');self.assertEqual(r.returncode,0);self.assertFalse(json.loads(r.stdout)['notifications_sent']);self.assertEqual(json.loads(r.stdout)['messages'],['normal','urgent'])
    def test_live_guard(self):self.assertNotEqual(self.call('push-normal').returncode,0)
    def test_probe_guard(self):self.assertNotEqual(self.call('ebay-probe').returncode,0)
    def test_receipt_guard(self):self.assertNotEqual(self.call('receipt').returncode,0)
