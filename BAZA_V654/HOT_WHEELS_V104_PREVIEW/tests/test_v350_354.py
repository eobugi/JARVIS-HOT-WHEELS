import copy,json,tempfile,subprocess,sys,unittest
from pathlib import Path
from jarvis_hw import market_changes_v354 as m
from jarvis_hw.transfer import encoded
from jarvis_hw.workflow import digest
from test_v61 import lot,row,csv_rows
from jarvis_hw.sold_evidence_v59 import prepare
from test_v320_324 import C
from test_v330_334 import POL
CAP='2026-12-11T08:59:00Z';NOW='2026-12-11T09:00:00Z';OLD='2026-12-11T08:58:00Z';ID='123456789012'
def item(price='4',**kw):
    return dict(dict(itemId='v1|'+ID+'|0',title='Hot Wheels Toyota Supra',buyingOptions=['FIXED_PRICE'],price={'value':price,'currency':'EUR'},shippingOptions=[{'shippingCost':{'value':'1','currency':'EUR'}}]),**kw)
def capture(*items,at=CAP,scope='same query page DE'):
    return m.intake(json.dumps({'itemSummaries':list(items)}).encode(),at,NOW,'synthetic_fixture',scope)
class Base(unittest.TestCase):
    def setUp(self):
        self.c=capture(item());self.l=lot();self.l['declared_quantity']=1;self.l['rows']=self.l['rows'][:1];self.p=prepare(self.l,csv_rows([row(i,item_eur='20',sold_date='2026-12-10') for i in (1,2,3)]),'2026-12-11',reviewed=True)
    def reviews(self):return {ID:dict(capture_sha256=digest(encoded(self.c)),listing_id=ID,confirmed_active=True,lot_confirmed=True,lot=self.l,packets=[self.p])}
    def rank(self,reviews=None):return m.rank_fixed(self.c,self.reviews() if reviews is None else reviews,NOW,C,5000)
    def run_market(self,prior=None):return m.run(self.c,prior,self.reviews(),NOW,C,5000,POL)
class V350(Base):
    def test_fixed(self):
        r=self.c['snapshot']['rows'][0];self.assertEqual((r['format'],r['bid_cents'],r['status'],r['ends_at']),('fixed',400,'unknown',None))
    def test_mixed(self):
        r=capture(item(buyingOptions=['AUCTION','FIXED_PRICE'],currentBidPrice={'value':'2','currency':'EUR'}))['snapshot']['rows'][0];self.assertEqual((r['format'],r['bid_cents']),('auction',200))
    def test_shipping(self):self.assertIsNone(capture(item(shippingOptions=[]))['snapshot']['rows'][0]['shipping_cents'])
    def test_duplicates(self):self.assertRaises(ValueError,capture,item(),item())
class V351(Base):
    def test_profit(self):self.assertEqual(self.rank()['ranked'][0]['valuation']['forecast']['profit_before_tax_eur'],'12.00')
    def test_review_required(self):self.assertEqual(self.rank({})['review_queue'][0]['state'],'needs_listing_review')
    def test_stale_review(self):
        e=self.reviews();self.c=capture(item('5'));self.assertEqual(self.rank(e)['review_queue'][0]['state'],'invalid_or_changed_evidence')
    def test_no_sales(self):
        e=self.reviews();e[ID]['packets']=[];self.assertEqual(self.rank(e)['review_queue'][0]['state'],'needs_sold_comparisons')
    def test_budget_ceiling(self):self.assertEqual(m.rank_fixed(self.c,self.reviews(),NOW,C,700)['ranked'][0]['valuation']['maximum_price_eur'],'6.00')
    def test_over_budget(self):self.assertEqual(len(m.rank_fixed(self.c,self.reviews(),NOW,C,300)['excluded']),1)
class V352(Base):
    def test_baseline(self):self.assertEqual(m.changes(self.c)['events'][0]['event'],'baseline')
    def test_drop(self):self.assertEqual(m.changes(self.c,capture(item('5'),at=OLD))['events'][0]['drop_cents'],100)
    def test_shipping_offsets_drop(self):
        old=capture(item('5',shippingOptions=[{'shippingCost':{'value':'0','currency':'EUR'}}]),at=OLD);self.assertEqual(m.changes(self.c,old)['events'][0]['event'],'changed')
    def test_new_and_missing(self):
        old=capture(item(itemId='v1|123456789013|0'),at=OLD);r=m.changes(self.c,old);self.assertEqual(r['events'][0]['event'],'newly_seen');self.assertEqual(r['missing_from_page'],['123456789013']);self.assertFalse(r['missing_means_sold'])
    def test_scope_and_time(self):
        for prior in (capture(item(),at=OLD,scope='other'),self.c):self.assertRaises(ValueError,m.changes,self.c,prior)
    def test_changed_title(self):self.assertEqual(m.changes(self.c,capture(item('5',title='other'),at=OLD))['events'][0]['event'],'changed')
class V353(Base):
    def test_no_baseline_alert(self):self.assertEqual(self.run_market()['intents'],[])
    def test_drop_alert(self):
        r=self.run_market(capture(item('8'),at=OLD));self.assertEqual(len(r['intents']),1);self.assertEqual(r['intents'][0]['delivery_status'],'not_sent');self.assertNotEqual(r['intents'][0]['sound'],'magic');self.assertFalse(r['notifications_sent'])
    def test_no_change_alert(self):self.assertEqual(self.run_market(capture(item(),at=OLD))['intents'],[])
    def test_no_review_alert(self):self.assertEqual(m.run(self.c,capture(at=OLD),{},NOW,C,5000,POL)['intents'],[])
class V354(Base):
    def test_cli(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);args=[sys.executable,'-B','-m','jarvis_hw.market_changes_v354','run','--now',NOW,'--max-total-cents','5000','--out',str(p/'out.json')]
            for k,v in [('current',self.c),('previous',capture(at=OLD)),('reviews',self.reviews()),('costs',C),('alarm-policy',POL)]:
                f=p/(k+'.json');f.write_text(json.dumps(v));args+=['--'+k,str(f)]
            r=subprocess.run(args,capture_output=True);self.assertEqual(r.returncode,0,r.stderr);old=(p/'out.json').read_bytes();self.assertEqual(len(json.loads(old)['intents']),1);self.assertNotEqual(subprocess.run(args,capture_output=True).returncode,0);self.assertEqual((p/'out.json').read_bytes(),old)
