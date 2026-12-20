import copy,json,sqlite3,tempfile,unittest,subprocess,sys
from pathlib import Path
from contextlib import closing
from jarvis_hw import reviewed_auction_v130 as r,receipt_reconcile_v131 as rc,alert_budget_v132 as b,outbox_audit_v133 as a,reviewed_alarm_v134 as c,auction_state_v122 as j,delivery_queue_v125 as q
from jarvis_hw.workflow import digest
from test_v120_124 import CAP,NOW,CAP2,NOW2,PROFILE,packet
import test_v125_129 as previous

def sample(cap=CAP,now=NOW,**changes):
    item=dict(previous.V128.item,currentBidPrice={'value':'40.00','currency':'EUR'},**{})
    item.update(changes);raw=json.dumps({'itemSummaries':[item]}).encode()
    rev=dict(raw_sha256=digest(raw),listing_id='123456789012',reviewed_at=now,quantity=25,shipping_cents=500,bid_cents=4000,active_confirmed=True,shipping_for_destination_confirmed=True,quantity_confirmed=True,ends_at='2026-12-11T08:10:00+00:00',title='Hot Wheels Sammlung')
    return raw,cap,rev,now
class V130(unittest.TestCase):
    def test_roundtrip(self):
        x=r.build(*sample());p=r.verify(x,NOW);self.assertEqual(p['snapshot']['rows'][0]['declared_quantity'],25);self.assertFalse(x['source_authenticated'])
    def test_hash(self):
        raw,cap,rev,now=sample();rev['raw_sha256']='x';self.assertRaises(ValueError,r.build,raw,cap,rev,now)
    def test_stale(self):self.assertRaises(ValueError,r.verify,r.build(*sample()),NOW2)
    def test_unknown_bid(self):self.assertRaises(ValueError,r.build,*sample(currentBidPrice=None))
    def test_unknown_shipping(self):self.assertRaises(ValueError,r.build,*sample(shippingOptions=[{},{}]))
    def test_review_required(self):
        for k in ('active_confirmed','shipping_for_destination_confirmed','quantity_confirmed'):
            raw,cap,rev,now=sample();rev[k]=False;self.assertRaises(ValueError,r.build,raw,cap,rev,now)
    def test_quantity(self):
        raw,cap,rev,now=sample();rev['quantity']=True;self.assertRaises(ValueError,r.build,raw,cap,rev,now)
    def test_tamper(self):
        x=r.build(*sample());x['packet']['snapshot']['rows'][0]['declared_quantity']=99;self.assertRaises(ValueError,r.verify,x,NOW)
    def test_changed_title(self):self.assertRaises(ValueError,r.build,*sample(title='different'))
    def test_duplicate_json(self):
        raw,cap,rev,now=sample();raw=b'{"itemSummaries":[],"itemSummaries":[]}';rev['raw_sha256']=digest(raw);self.assertRaises(ValueError,r.build,raw,cap,rev,now)
    def test_capture(self):
        raw,cap,_,_=sample();calls=[]
        def request(req):calls.append(req.method);return 200,raw,{}
        x=r.capture('Hot Wheels',authorized=True,request=request,env={'JARVIS_EBAY_ACCESS_TOKEN':'test'},clock=lambda:cap);self.assertEqual(x['raw'],raw);self.assertEqual(x['raw_sha256'],digest(raw));self.assertEqual(calls,['GET'])
    def test_capture_guard(self):self.assertRaises(ValueError,r.capture,'Hot Wheels',request=lambda _:self.fail())
    def test_capture_denied(self):self.assertEqual(r.capture('Hot Wheels',authorized=True,request=lambda _:(403,b'private',{}),env={'JARVIS_EBAY_ACCESS_TOKEN':'test'}),{'state':'unavailable'})
    def test_ended(self):self.assertRaises(ValueError,r.build,*sample(itemEndDate='2026-12-11T07:59:00Z'))
class Temp(unittest.TestCase):
    def setUp(self):self.tmp=tempfile.TemporaryDirectory();self.d=Path(self.tmp.name)
    def tearDown(self):self.tmp.cleanup()
class V131(Temp):
    def setUp(self):
        super().setUp();self.j=self.d/'j';self.q=self.d/'q';self.p=self.d/'p';j.ingest(self.j,packet(CAP2),PROFILE,NOW2);q.sync(self.q,self.j,NOW2);self.id=q.rows(self.q)[0]['id'];q.claim(self.q,self.id,NOW2);q.finish(self.q,self.id,NOW2,'accepted',provider_id='r'*30)
    def reconcile(self,reply,now=NOW2):return rc.reconcile(self.p,self.q,self.id,now,lambda _:reply)
    def test_ack(self):
        self.assertEqual(self.reconcile(dict(state='acknowledged',receipt='r'*30)),'acknowledged');self.assertEqual(q.rows(self.q)[0]['state'],'acknowledged')
    def test_wrong_receipt(self):self.assertEqual(self.reconcile(dict(state='acknowledged',receipt='x'*30)),'unknown');self.assertEqual(q.rows(self.q)[0]['state'],'accepted')
    def test_pending_throttle(self):
        self.assertEqual(self.reconcile(dict(state='pending',receipt='r'*30)),'pending');self.assertEqual(self.reconcile({}),'throttled');self.assertEqual(self.reconcile(dict(state='acknowledged',receipt='r'*30),'2026-12-11T09:08:36+01:00'),'acknowledged')
    def test_expired(self):
        self.assertEqual(self.reconcile(dict(state='expired',receipt='r'*30)),'expired');self.assertEqual(self.reconcile({}),'expired');self.assertEqual(q.rows(self.q)[0]['state'],'accepted')
    def test_local_ack(self):q.acknowledge(self.q,self.id,NOW2,'r'*30);self.assertEqual(self.reconcile({}),'local_ack_unverified')
    def test_recover_ack(self):
        with rc.store(self.p) as db:db.execute('INSERT INTO polls VALUES (?,?,?,?)',(self.id,'r'*30,NOW2,'acknowledged'))
        self.assertEqual(self.reconcile({}),'acknowledged');self.assertEqual(q.rows(self.q)[0]['state'],'acknowledged')
    def test_unknown_exception(self):self.assertEqual(rc.reconcile(self.p,self.q,self.id,NOW2,lambda _:1/0),'unknown')
class V132(Temp):
    def test_spacing(self):
        p=self.d/'b';self.assertEqual(b.reserve(p,'x',NOW),0);self.assertEqual(b.reserve(p,'y',NOW),5);self.assertEqual(b.reserve(p,'y','2026-12-11T09:00:06+01:00'),0)
    def test_hour(self):
        p=self.d/'b';b.reserve(p,'x',NOW,max_per_hour=1);self.assertEqual(b.reserve(p,'y',NOW2,max_per_hour=1),3090)
    def test_rollback(self):
        p=self.d/'b';b.reserve(p,'x',NOW2);self.assertRaises(ValueError,b.reserve,p,'y',NOW)
    def test_invalid(self):self.assertRaises(ValueError,b.reserve,self.d/'b','x',NOW,max_per_hour=True)
    def test_transport_uncertain(self):
        p=self.d/'b';f=b.wrap(p,lambda _:1/0);payload=dict(event_id='x',as_of=NOW);self.assertRaises(ZeroDivisionError,f,payload);self.assertEqual(f(payload)['state'],'rejected_retry')
class V133(Temp):
    def setUp(self):super().setUp();self.j=self.d/'j';self.q=self.d/'q';j.ingest(self.j,packet(),PROFILE,NOW);q.sync(self.q,self.j,NOW)
    def test_roundtrip(self):x=a.inspect(self.q,self.j);self.assertEqual(x,a.inspect(self.q,self.j,expected=x))
    def test_deletion(self):
        with closing(sqlite3.connect(self.q)) as db, db:db.execute('DELETE FROM outbox')
        self.assertRaises(ValueError,a.inspect,self.q,self.j)
    def test_unknown(self):
        k=q.rows(self.q)[0]['id'];q.claim(self.q,k,NOW);q.finish(self.q,k,NOW,'unknown');self.assertEqual(a.inspect(self.q,self.j)['unresolved'],1)
    def test_invalid_state(self):
        with closing(sqlite3.connect(self.q)) as db, db:db.execute("UPDATE outbox SET state='accepted'")
        self.assertRaises(ValueError,a.inspect,self.q,self.j)
    def test_external_checkpoint(self):
        x=a.inspect(self.q,self.j);q.claim(self.q,q.rows(self.q)[0]['id'],NOW);self.assertRaises(ValueError,a.inspect,self.q,self.j,expected=x)
class V134(Temp):
    def test_escalation(self):
        p=self.d/'sim';first=c.cycle(p,r.build(*sample()),PROFILE,NOW);self.assertEqual(first['outcomes'],['accepted']);self.assertFalse(first['notifications_sent']);self.assertEqual(c.cycle(p,r.build(*sample()),PROFILE,NOW)['outcomes'],[]);second=c.cycle(p,r.build(*sample(CAP2,NOW2)),PROFILE,NOW2);self.assertEqual(second['simulated_messages'][0]['priority'],'urgent');self.assertEqual(second['checkpoint']['events'],2)
    def test_no_live_cli(self):self.assertNotEqual(subprocess.run([sys.executable,'-m','jarvis_hw.reviewed_alarm_v134','--confirm-live'],capture_output=True).returncode,0)
    def test_nonempty(self):
        p=self.d/'sim';p.mkdir();(p/'foreign').write_text('x');self.assertRaises(ValueError,c.cycle,p,r.build(*sample()),PROFILE,NOW)
    def test_expired_review(self):self.assertRaises(ValueError,c.cycle,self.d/'sim',r.build(*sample()),PROFILE,NOW2)
    def test_missing_evidence(self):
        p=self.d/'sim';c.cycle(p,r.build(*sample()),PROFILE,NOW);next(p.glob('evidence_*.json')).unlink();self.assertRaises(ValueError,c.cycle,p,r.build(*sample(CAP2,NOW2)),PROFILE,NOW2)
    def test_ineligible(self):
        raw,cap,rev,now=sample();rev['quantity']=1;x=c.cycle(self.d/'sim',r.build(raw,cap,rev,now),PROFILE,NOW);self.assertEqual(x['outcomes'],[])
