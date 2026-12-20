import copy,json,tempfile,subprocess,sys,unittest
from pathlib import Path
from test_v130_134 import sample
from test_v61 import lot,row,packet
from test_v320_324 import C
from jarvis_hw import collection_search_v329 as o,reviewed_auction_v130 as r,auction_lot_link_v153 as l
from jarvis_hw.workflow import digest

def fixture(i=123456789012,bid=400,shipping=100,q=3,price='20',title='Hot Wheels Konvolut Sammlung',sold=True):
    raw,cap,rev,now=sample();data=json.loads(raw);item=data['itemSummaries'][0];item.update(itemId=f'v1|{i}|0',title=title,currentBidPrice={'value':str(bid/100),'currency':'EUR'},shippingOptions=[{'shippingCost':{'value':str(shipping/100),'currency':'EUR'}}]);raw=json.dumps(data).encode()
    rev.update(raw_sha256=digest(raw),listing_id=str(i),quantity=q,title=title,bid_cents=bid,shipping_cents=shipping)
    ev=r.build(raw,cap,rev,now);ll=lot();ll['declared_quantity']=q;link=l.bind(ev,ll,now,confirmed=True)
    sales=[row(j,item_eur=price,sold_date='2026-12-10') for j in (1,2,3)]
    b=dict(link=link,evidence=ev,lot=ll,packets=[packet(ll,sales)] if sold else [])
    snap=copy.deepcopy(ev['packet']['snapshot']);snap['source']='synthetic_fixture';return snap,b,now
P=dict(brand_aliases=['Hot Wheels','Hotwheels','Hot Weels'],collection_phrases=['Sammlung','Konvolut','Paket','Sammlungsauflösung'],min_quantity=2,max_total_cents=5000,min_remaining_seconds=1,max_remaining_seconds=3600,max_snapshot_age_seconds=120,min_coverage_percent=50)
class Base(unittest.TestCase):
    def setUp(self):self.s,self.b,self.now=fixture();self.id=self.s['rows'][0]['id'];self.p=copy.deepcopy(P)
    def calc(self,bundles=None,**kw):return o.search(self.s,self.p,{self.id:self.b} if bundles is None else bundles,self.now,C,**kw)
class V325(Base):
    def test_unknown_quantity_phrase(self):
        self.s['rows'][0]['declared_quantity']=None;self.assertTrue(o.discover(self.s,self.p,self.now)[0]['discovered']);self.s['rows'][0]['title']='Hot Wheels Supra';self.assertFalse(o.discover(self.s,self.p,self.now)[0]['discovered'])
    def test_known_quantity(self):
        self.s['rows'][0]['title']='Hot Weels Autos';self.assertTrue(o.discover(self.s,self.p,self.now)[0]['discovered'])
    def test_filters(self):
        for k,v in [('declared_quantity',1),('format','fixed'),('status','unknown'),('bid_cents',None),('ends_at',None),('shipping_cents',5001),('title','Matchbox Konvolut')]:
            with self.subTest(k=k):
                s=copy.deepcopy(self.s);s['rows'][0][k]=v;self.assertFalse(o.discover(s,self.p,self.now)[0]['discovered'])
    def test_stale(self):self.assertRaises(ValueError,o.discover,self.s,self.p,'2026-12-11T09:05:00+01:00')
class V326(Base):
    def test_unknown_reviewed_quantity(self):
        self.s['rows'][0]['declared_quantity']=None;self.assertEqual(self.calc()['ranked_partial'][0]['valuation']['quantity'],3)
    def test_quantity_conflict(self):
        self.s['rows'][0]['declared_quantity']=4;self.assertEqual(self.calc()['review_queue'][0]['state'],'invalid_or_changed_evidence')
    def test_changed_bid(self):
        self.s['rows'][0]['bid_cents']+=1;self.assertEqual(self.calc()['review_queue'][0]['state'],'invalid_or_changed_evidence')
    def test_changed_lot(self):
        self.b['lot']['declared_quantity']=4;self.assertEqual(self.calc()['review_queue'][0]['state'],'invalid_or_changed_evidence')
class V327(Base):
    def test_partial(self):
        v=self.calc()['ranked_partial'][0]['valuation'];self.assertEqual((v['priced'],v['unidentified'],v['unpriced']),(2,1,1));self.assertEqual(v['forecast']['profit_before_tax_eur'],'29.00');self.assertEqual(v['maximum_bid_eur'],'31.00');self.assertFalse(v['complete_valuation'])
    def test_budget(self):
        self.p['max_total_cents']=700;self.assertEqual(self.calc()['ranked_partial'][0]['valuation']['maximum_bid_eur'],'6.00')
    def test_sell_discount(self):
        v=self.calc(discount='25',sell_percent='50')['ranked_partial'][0]['valuation'];self.assertEqual(v['assumed_sold'],1);self.assertEqual(v['unsold_or_unpriced'],2);self.assertEqual(v['forecast']['gross_eur'],'15.00')
    def test_full(self):
        self.s,self.b,self.now=fixture(q=2);v=self.calc()['ranked_full'][0]['valuation'];self.assertTrue(v['complete_valuation']);self.assertFalse(v['physical_count_confirmed'])
class V328(Base):
    def test_no_review(self):self.assertEqual(self.calc({})['review_queue'][0]['state'],'needs_listing_review')
    def test_no_sales(self):
        self.b['packets']=[];self.assertEqual(self.calc()['review_queue'][0]['state'],'needs_sold_comparisons')
    def test_coverage_threshold(self):
        self.p['min_coverage_percent']=67;self.assertEqual(self.calc()['review_queue'][0]['state'],'insufficient_coverage')
    def test_partial_loss_review(self):
        self.s,self.b,self.now=fixture(bid=4000);self.assertEqual(self.calc()['review_queue'][0]['state'],'below_scenario_target')
    def test_rank_separate(self):
        s,b,_=fixture(i=123456789013,bid=100);s2,b2,_=fixture(i=123456789014,q=2);self.s['rows']+=s['rows']+s2['rows'];rr=self.calc({self.id:self.b,s['rows'][0]['id']:b,s2['rows'][0]['id']:b2});self.assertEqual([x['id'] for x in rr['ranked_partial']],[s['rows'][0]['id'],self.id]);self.assertEqual(len(rr['ranked_full']),1);self.assertFalse(rr['automatic_bid']);self.assertFalse(rr['notifications_sent'])
    def test_zero_assumed_sales(self):self.assertEqual(self.calc(sell_percent='10')['review_queue'][0]['state'],'no_assumed_sales')
class V329(Base):
    def test_cli(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);args=[sys.executable,'-B','-m','jarvis_hw.collection_search_v329','--now',self.now,'--out',str(p/'out.json')]
            for k,v in [('snapshot',self.s),('policy',self.p),('bundles',{self.id:self.b}),('costs',C)]:
                f=p/(k+'.json');f.write_text(json.dumps(v));args+=['--'+k,str(f)]
            x=subprocess.run(args,capture_output=True);self.assertEqual(x.returncode,0,x.stderr);old=(p/'out.json').read_bytes();self.assertEqual(len(json.loads(old)['ranked_partial']),1);self.assertNotEqual(subprocess.run(args,capture_output=True).returncode,0);self.assertEqual((p/'out.json').read_bytes(),old)
