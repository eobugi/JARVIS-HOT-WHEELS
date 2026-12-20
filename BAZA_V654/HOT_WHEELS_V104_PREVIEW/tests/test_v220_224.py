import json, tempfile, unittest, sqlite3
from pathlib import Path
from contextlib import closing
from unittest.mock import patch
from jarvis_hw import ebay_gate_v220 as gate, ebay_read_v221 as reader, ebay_trial_store_v222 as store, ebay_review_v223 as review, ebay_acceptance_v224 as cli, alarm_trial_store_v216 as alarms
H='0'*64; M='simulation'; T='2026-01-01T00:00:00Z'; E='2026-01-01T01:00:00+00:00'; ID='123456789012'
ROW=dict(itemId='v1|'+ID+'|0',title='Hot Wheels Sammlung',buyingOptions=['AUCTION'],currentBidPrice={'currency':'EUR','value':'20.00'},shippingOptions=[{'shippingCost':{'currency':'EUR','value':'5.00'}}],itemEndDate=E)
RAW=json.dumps({'total':1,'itemSummaries':[ROW]}).encode()
class Base(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.p=Path(self.tmp.name)/'read.sqlite';self.a=Path(self.tmp.name)/'alarm.sqlite';alarms.create(self.a,H,M)
    def complete(self):
        for pr in ('normal','urgent'):
            alarms.claim(self.a,H,M,pr);alarms.finish(self.a,H,M,pr,'accepted','R'*30 if pr=='urgent' else None)
            with alarms.store(self.a,H,M) as (db,_):db.execute('UPDATE trials SET observed=1 WHERE priority=?',(pr,))
        with alarms.store(self.a,H,M) as (db,_):db.execute("UPDATE trials SET poll_state='acknowledged',polled=? WHERE priority='urgent'",(T,))
        return gate.check_alarm_gate(self.a,H,M)
    def init(self):
        tag=self.complete();store.create(self.p,H,M,tag,'Hot Wheels');return tag
    def fill(self):
        tag=self.init();store.claim(self.p,H,M,tag);store.finish(self.p,H,M,reader.read_once('Hot Wheels','fixture',authorized=True,request=lambda req:(200,RAW,{}),clock=lambda:T))
class V220(Base):
    def test_query(self):self.assertEqual(gate.query_text('Hot Wheels Sammlung'),'Hot Wheels Sammlung')
    def test_bad_query(self):
        for x in ('','  abc','x\n','a'*101,None):
            with self.assertRaises(ValueError):gate.query_text(x)
    def test_token(self):self.assertEqual(gate.token_env('opaque!token')['JARVIS_EBAY_ACCESS_TOKEN'],'opaque!token')
    def test_bad_token(self):
        for x in ('','abc\n','a b','ü',None):
            with self.assertRaises(ValueError):gate.token_env(x)
    def test_incomplete(self):
        with self.assertRaises(ValueError):gate.check_alarm_gate(self.a,H,M)
    def test_complete(self):self.assertEqual(len(self.complete()),8)
    def test_linux_gate(self):
        with patch.object(gate.platform,'system',return_value='Linux'),self.assertRaises(ValueError):gate.check_alarm_gate(self.a,H,'local')
class V221(unittest.TestCase):
    def read(self,code,raw):return reader.read_once('Hot Wheels','fixture',authorized=True,request=lambda req:(code,raw,{}),clock=lambda:T)
    def test_http_request(self):
        calls=[]
        def request(req):calls.append(req);return 200,RAW,{}
        r=reader.read_once('Hot Wheels','fixture',authorized=True,request=request,clock=lambda:T);self.assertEqual(r['state'],'received');self.assertEqual(len(calls),1);self.assertEqual(calls[0].method,'GET');self.assertEqual(calls[0].get_header('X-ebay-c-marketplace-id'),'EBAY_DE');self.assertNotIn('fixture',calls[0].full_url)
    def test_denial(self):
        for code,state in ((400,'bad_request'),(401,'token_rejected'),(403,'access_denied'),(429,'rate_limited'),(500,'provider_unavailable')):self.assertEqual(self.read(code,b'private error text'),{'state':state})
    def test_empty(self):self.assertEqual(self.read(200,b'{"total":0}')['state'],'empty')
    def test_ambiguous(self):self.assertEqual(self.read(200,b'{}')['state'],'invalid_response')
    def test_skipped(self):self.assertEqual(self.read(200,b'{"total":1,"itemSummaries":[{}]}')['state'],'no_reviewable_rows')
    def test_duplicate_json(self):self.assertEqual(self.read(200,b'{"total":0,"total":0}')['state'],'invalid_response')
    def test_bad_json(self):self.assertEqual(self.read(200,b'not json')['state'],'invalid_response')
    def test_network(self):
        def request(req):raise OSError('secret')
        self.assertEqual(reader.read_once('x','fixture',authorized=True,request=request),{'state':'network_unknown'})
    def test_no_consent(self):
        with self.assertRaises(ValueError):reader.read_once('x','fixture',request=lambda req:self.fail())
class V222(Base):
    def test_new(self):self.init();self.assertEqual(store.status(self.p,H,M)['state'],'new')
    def test_wrong_tag(self):
        tag=self.init();other='11111111' if tag!='11111111' else '22222222'
        with self.assertRaises(ValueError):store.claim(self.p,H,M,other)
    def test_wrong_session_review(self):
        tag=self.init();store.check_session(self.p,H,M,tag)
        other="0"*8 if tag!="0"*8 else "1"*8
        with self.assertRaises(ValueError):store.check_session(self.p,H,M,other)
    def test_crash_no_retry(self):
        tag=self.init();store.claim(self.p,H,M,tag)
        with self.assertRaises(ValueError):store.claim(self.p,H,M,tag)
        self.assertEqual(store.status(self.p,H,M)['state'],'reading')
    def test_received(self):self.fill();self.assertEqual(store.capture(self.p,H,M),(RAW,T));self.assertEqual(store.status(self.p,H,M)['rows'],1)
    def test_no_overwrite(self):
        tag=self.init()
        with self.assertRaises(FileExistsError):store.create(self.p,H,M,tag,'x')
    def test_failed(self):
        tag=self.init();store.claim(self.p,H,M,tag);store.finish(self.p,H,M,{'state':'token_rejected'});self.assertEqual(store.status(self.p,H,M)['state'],'token_rejected')
    def test_tamper(self):
        self.fill()
        with closing(sqlite3.connect(self.p)) as db, db:db.execute("UPDATE trial SET raw=X'00'")
        with self.assertRaises(ValueError):store.status(self.p,H,M)
    def test_bad_result(self):
        tag=self.init();store.claim(self.p,H,M,tag)
        with self.assertRaises(ValueError):store.finish(self.p,H,M,dict(state='received',raw=RAW,captured_at=T,raw_sha256=H))
class V223(Base):
    def setUp(self):super().setUp();self.fill()
    def confirm(self,now=T,bid=2000,shipping=500,ok=True,end=E):return review.confirm(self.p,H,M,now,ID,20,bid,shipping,end,active=ok,destination=True,confirmed=True)
    def test_options(self):self.assertTrue(review.options(self.p,H,M,T)[0]['review_possible'])
    def test_confirm(self):self.assertTrue(self.confirm()['operator_declared']);self.assertFalse(self.confirm()['notification_sent'])
    def test_changed_bid(self):
        with self.assertRaises(ValueError):self.confirm(bid=2001)
    def test_changed_shipping(self):
        with self.assertRaises(ValueError):self.confirm(shipping=501)
    def test_stale(self):
        with self.assertRaises(ValueError):self.confirm(now='2026-01-01T00:02:01Z')
    def test_unconfirmed(self):
        with self.assertRaises(ValueError):self.confirm(ok=False)
class V224(Base):
    def test_demo(self):self.assertTrue(cli.demo()['reviewed']);self.assertFalse(cli.demo()['network_used'])
    def test_no_live_mock(self):
        self.init()
        with self.assertRaises(ValueError):cli.execute(self.p,self.a,H,M,'fixture',authorized=True)
    def test_no_consent(self):
        self.init()
        with self.assertRaises(ValueError):cli.execute(self.p,self.a,H,M,'fixture',request=lambda req:self.fail())
    def test_execute(self):
        self.init();r=cli.execute(self.p,self.a,H,M,'fixture',authorized=True,request=lambda req:(200,RAW,{}),clock=lambda:T);self.assertEqual(r['state'],'received')
    def test_unfinished_alarms(self):
        store.create(self.p,H,M,'00000000','x')
        with self.assertRaises(ValueError):cli.execute(self.p,self.a,H,M,'fixture',authorized=True,request=lambda req:self.fail())
