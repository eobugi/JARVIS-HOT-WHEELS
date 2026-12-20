import copy, unittest, sqlite3, json
from jarvis_hw import capture_select_v150 as s,capture_approval_v151 as a,capture_delivery_v152 as d,auction_lot_link_v153 as l,auction_valuation_v154 as v,reviewed_auction_v130 as r,durable_schedule_v143 as schedule
from test_v145_149 import Temp,result,NOW,T1
from test_v130_134 import sample
from test_v61 import lot,row,packet,COST,S
ID='123456789012'

class Setup(Temp):
    def init(self,mode='fixture'):
        self.start();self.tick(mode=mode)
        return s.select(self.cfg,self.dir,ID,NOW)[0]
    def approve(self,mode='fixture'):
        sel=self.init(mode);return a.prepare(self.cfg,self.dir,sel,25,NOW,confirmed=True)

class V150(Setup):
    def test_selected(self):
        x=self.init();self.assertEqual(x['total_cents'],4500);self.assertEqual(x['mode'],'fixture');self.assertFalse(x['source_authenticated'])
    def test_missing(self):
        self.start();self.assertRaises(ValueError,s.select,self.cfg,self.dir,ID,NOW)
    def test_stale(self):
        self.init();self.assertRaises(ValueError,s.select,self.cfg,self.dir,ID,'2026-12-11T09:02:02+01:00')
    def test_stopped(self):
        self.init();schedule.stop(self.dir/'schedule.sqlite');self.assertRaises(ValueError,s.select,self.cfg,self.dir,ID,NOW)
    def test_unresolved(self):
        self.init();self.tick(T1,capture=lambda q:{});self.assertRaises(ValueError,s.select,self.cfg,self.dir,ID,T1)
    def test_changed_capture(self):
        x=self.init();self.tick(T1);y,_=s.select(self.cfg,self.dir,ID,T1);self.assertNotEqual(x['capture_sha256'],y['capture_sha256']);self.assertEqual(y['number'],2)
    def test_over_budget(self):
        self.start();self.tick(capture=lambda q:result(raw=sample(currentBidPrice={'value':'60','currency':'EUR'})[0]));self.assertRaises(ValueError,s.select,self.cfg,self.dir,ID,NOW)
class V151(Setup):
    def test_permit(self):
        p=self.approve();e,permit=a.verify(self.cfg,self.dir,p,NOW,'SEND '+p['approval_code']);self.assertEqual(permit['total_cents'],4500);self.assertEqual(e['review']['quantity'],25)
    def test_confirmation(self):
        x=self.init();self.assertRaises(ValueError,a.prepare,self.cfg,self.dir,x,25,NOW)
    def test_low_qty(self):
        x=self.init();self.assertRaises(ValueError,a.prepare,self.cfg,self.dir,x,1,NOW,confirmed=True)
    def test_wrong_code(self):
        p=self.approve();self.assertRaises(ValueError,a.verify,self.cfg,self.dir,p,NOW,'SEND nope')
    def test_tamper(self):
        p=self.approve();p['evidence']['review']['quantity']=30;self.assertRaises(ValueError,a.verify,self.cfg,self.dir,p,NOW,'SEND '+p['approval_code'])
    def test_superseded(self):
        p=self.approve();self.tick(T1);self.assertRaises(ValueError,a.verify,self.cfg,self.dir,p,T1,'SEND '+p['approval_code'])
    def test_expired(self):
        p=self.approve();self.assertRaises(ValueError,a.verify,self.cfg,self.dir,p,'2026-12-11T09:01:02+01:00','SEND '+p['approval_code'])
class V152(Setup):
    def setup_send(self,mode='authorized_read'):
        p=self.approve(mode);self.ad=self.dir/'alarm';self.ad.mkdir(mode=0o700);self.calls=[];return p
    def send(self,p,**kw):
        args=dict(clock=lambda:NOW,authorized=True,transport=lambda *a,**k:self.calls.append(a) or dict(state='accepted',provider_id='abc123'));args.update(kw);return d.send_reviewed(self.cfg,self.dir,self.ad,p,'SEND '+p['approval_code'],**args)
    def test_send(self):
        p=self.setup_send();self.assertEqual(self.send(p)['state'],'accepted');self.assertEqual(len(self.calls),1);self.assertTrue(list(self.ad.glob('scheduled_approval_*.json')));self.assertTrue((self.ad/'one_shot.sqlite').is_file())
    def test_fixture_refused(self):
        p=self.setup_send('fixture');self.assertRaises(ValueError,self.send,p);self.assertEqual(self.calls,[])
    def test_no_authorization(self):
        p=self.setup_send();self.assertRaises(ValueError,self.send,p,authorized=False);self.assertFalse(list(self.ad.iterdir()))
    def test_duplicate(self):
        p=self.setup_send();self.send(p);self.assertRaises(FileExistsError,self.send,p);self.assertEqual(len(self.calls),1)
    def test_failed_transport(self):
        p=self.setup_send();self.assertEqual(self.send(p,transport=lambda *a,**k:1/0)['state'],'unknown');self.assertRaises(FileExistsError,self.send,p)
    def test_guard_after_reservation(self):
        p=self.setup_send();calls=[]
        def clock():
            calls.append(1)
            if len(calls)==3:schedule.stop(self.dir/'schedule.sqlite')
            return NOW
        self.assertEqual(self.send(p,clock=clock)['state'],'unknown');self.assertEqual(self.calls,[])
    def test_public_directory(self):
        p=self.setup_send();self.ad.chmod(0o755);self.assertRaises(ValueError,self.send,p)

class LotSetup(unittest.TestCase):
    def setUp(self):
        raw,cap,rev,now=sample();rev['quantity']=3;self.ev=r.build(raw,cap,rev,now);self.lot=lot();self.cost={k:x for k,x in COST.items() if k not in ('purchase','inbound')};self.link=l.bind(self.ev,self.lot,NOW,confirmed=True)
class V153(LotSetup):
    def test_link(self):self.assertEqual(l.verify(self.link,self.ev,self.lot,NOW),self.link);self.assertEqual(self.link['quantity'],3);self.assertFalse(self.link['photo_provenance_verified'])
    def test_no_confirmation(self):self.assertRaises(ValueError,l.bind,self.ev,self.lot,NOW)
    def test_qty(self):
        self.lot['declared_quantity']=4;self.assertRaises(ValueError,l.bind,self.ev,self.lot,NOW,confirmed=True)
    def test_tamper(self):
        self.link['bid_cents']=0;self.assertRaises(ValueError,l.verify,self.link,self.ev,self.lot,NOW)
    def test_stale(self):self.assertRaises(ValueError,l.verify,self.link,self.ev,self.lot,'2026-12-11T09:03:00+01:00')
class V154(LotSetup):
    def calc(self,packets,**kw):return v.estimate(self.link,self.ev,self.lot,packets,NOW,self.cost,[S],**kw)
    def test_no_sold(self):
        x=self.calc([]);self.assertEqual(x['coverage']['priced'],0);self.assertIsNone(x['scenarios'][0]['partial_bid_ceiling_eur']);self.assertIsNone(x['scenarios'][0]['forecast']);self.assertFalse(x['purchase_approved'])
    def test_real_cost_binding_fixture(self):
        p=packet(self.lot,[row(1),row(2),row(3)]);x=self.calc([p]);self.assertEqual(x['coverage']['priced'],2);self.assertEqual(x['current_bid_cents'],4000);self.assertEqual(x['inbound_cents'],500);self.assertEqual(x['assumptions']['purchase'],'40');self.assertEqual(x['assumptions']['inbound'],'5');self.assertFalse(x['source_verified']);self.assertFalse(x['automatic_bid']);self.assertLess(float(x['scenarios'][0]['headroom_eur']),0)
    def test_cost_override(self):
        self.cost['purchase']='0';self.assertRaises(ValueError,self.calc,[])
    def test_duplicate_sold(self):
        p=packet(self.lot,[row(1),row(2),row(3)]);x=self.calc([p,p]);self.assertEqual(x['coverage']['priced'],0);self.assertIsNone(x['scenarios'][0]['headroom_eur'])
    def test_insufficient_sold(self):self.assertEqual(self.calc([packet(self.lot,[row()])])['coverage']['unpriced'],3)
