import copy,json,tempfile,subprocess,sys,unittest
from pathlib import Path
from test_v130_134 import sample
from test_v61 import lot,row,packet,COST
from jarvis_hw import opportunity_search_v324 as o, reviewed_auction_v130 as r,auction_lot_link_v153 as l
from jarvis_hw.workflow import digest

def fixture(i=123456789012,bid=400,shipping=100,price='20',title='Hot Wheels Toyota Supra',sold=True):
    raw,cap,rev,now=sample();data=json.loads(raw);item=data['itemSummaries'][0];item.update(itemId=f'v1|{i}|0',title=title,currentBidPrice={'value':str(bid/100),'currency':'EUR'},shippingOptions=[{'shippingCost':{'value':str(shipping/100),'currency':'EUR'}}]);raw=json.dumps(data).encode()
    rev.update(raw_sha256=digest(raw),listing_id=str(i),quantity=1,title=title,bid_cents=bid,shipping_cents=shipping)
    ev=r.build(raw,cap,rev,now);ll=lot();ll['declared_quantity']=1;ll['rows']=ll['rows'][:1];link=l.bind(ev,ll,now,confirmed=True)
    sales=[row(j,item_eur=price,sold_date='2026-12-10') for j in (1,2,3)]
    b=dict(link=link,evidence=ev,lot=ll,packets=[packet(ll,sales)] if sold else [])
    snap=copy.deepcopy(ev['packet']['snapshot']);snap['source']='synthetic_fixture';return snap,b,now
P=dict(brand_aliases=['Hot Wheels','Hotwheels','Hot Weels'],phrases=['Toyota Supra','Supra'],max_total_cents=5000,min_remaining_seconds=1,max_remaining_seconds=3600,max_snapshot_age_seconds=120)
C={k:v for k,v in COST.items() if k not in ('purchase','inbound')}
class Base(unittest.TestCase):
    def setUp(self):self.s,self.b,self.now=fixture();self.id=self.s['rows'][0]['id'];self.p=copy.deepcopy(P)
    def calc(self,bundles=None,**kw):return o.search(self.s,self.p,{self.id:self.b} if bundles is None else bundles,self.now,C,**kw)
class V320(Base):
    def test_alias(self):
        self.s['rows'][0]['title']='Hot Weels Supra';self.assertTrue(o.discover(self.s,self.p,self.now)[0]['discovered'])
    def test_phrase_boundary(self):
        self.s['rows'][0]['title']='Hot Wheels Supraman';self.assertFalse(o.discover(self.s,self.p,self.now)[0]['discovered'])
    def test_filters(self):
        for k,v in [('declared_quantity',2),('format','fixed'),('bid_cents',None),('status','ended'),('ends_at',None),('shipping_cents',5001)]:
            with self.subTest(k=k):
                s=copy.deepcopy(self.s);s['rows'][0][k]=v;self.assertFalse(o.discover(s,self.p,self.now)[0]['discovered'])
    def test_stale(self):self.assertRaises(ValueError,o.discover,self.s,self.p,'2026-12-11T09:05:00+01:00')
class V321(Base):
    def test_bind(self):self.assertEqual(o.bind_single(self.s['rows'][0],self.s['captured_at'],self.b,self.now)['quantity'],1)
    def test_changed_bid(self):
        self.s['rows'][0]['bid_cents']+=1;self.assertEqual(self.calc()['review_queue'][0]['state'],'invalid_or_changed_evidence')
    def test_changed_capture(self):
        self.s['captured_at']=self.now;self.assertEqual(self.calc()['review_queue'][0]['state'],'invalid_or_changed_evidence')
    def test_multiple(self):
        self.b['lot']['declared_quantity']=2;self.assertEqual(self.calc()['review_queue'][0]['state'],'invalid_or_changed_evidence')
class V322(Base):
    def test_profit(self):
        v=self.calc()['ranked'][0]['valuation'];self.assertEqual(v['forecast']['profit_before_tax_eur'],'12.00');self.assertEqual(v['maximum_bid_eur'],'14.00');self.assertEqual(v['basis'],'recent_7');self.assertEqual(v['samples'],3)
    def test_budget(self):
        self.p['max_total_cents']=700;self.assertEqual(self.calc()['ranked'][0]['valuation']['maximum_bid_eur'],'6.00')
    def test_discount(self):self.assertEqual(self.calc(discount='25')['ranked'][0]['valuation']['forecast']['gross_eur'],'15.00')
    def test_no_profit(self):
        self.s,self.b,self.now=fixture(bid=2000);self.assertEqual(self.calc()['excluded'][0]['state'],'below_profit_or_budget_target')
class V323(Base):
    def test_no_review(self):self.assertEqual(self.calc({})['review_queue'][0]['state'],'needs_listing_review')
    def test_no_sales(self):
        self.b['packets']=[];r=self.calc();self.assertEqual(r['review_queue'][0]['state'],'needs_sold_comparisons');self.assertEqual(r['ranked'],[])
    def test_rank(self):
        s,b,_=fixture(i=123456789013,bid=100);self.s['rows']+=s['rows'];rr=self.calc({self.id:self.b,s['rows'][0]['id']:b});self.assertEqual([x['id'] for x in rr['ranked']],[s['rows'][0]['id'],self.id]);self.assertFalse(rr['automatic_bid']);self.assertFalse(rr['notifications_sent'])
    def test_unbound(self):self.assertRaises(ValueError,self.calc,{'123456789999':self.b})
    def test_cost_policy_even_empty(self):self.assertRaises(ValueError,o.search,self.s,self.p,{},self.now,{})
class V324(Base):
    def test_cli(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);args=[sys.executable,'-B','-m','jarvis_hw.opportunity_search_v324','--now',self.now,'--out',str(p/'out.json')]
            for k,v in [('snapshot',self.s),('policy',self.p),('bundles',{self.id:self.b}),('costs',C)]:
                f=p/(k+'.json');f.write_text(json.dumps(v));args+=['--'+k,str(f)]
            x=subprocess.run(args,capture_output=True);self.assertEqual(x.returncode,0,x.stderr);old=(p/'out.json').read_bytes();self.assertEqual(len(json.loads(old)['ranked']),1);self.assertNotEqual(subprocess.run(args,capture_output=True).returncode,0);self.assertEqual((p/'out.json').read_bytes(),old)
