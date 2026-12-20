import copy,json,sqlite3
from pathlib import Path
from contextlib import closing
from jarvis_hw import market_monitor_v369 as m, market_panel_v359 as panel, market_data_v364 as vault
from jarvis_hw.transfer import encoded
from jarvis_hw.workflow import digest
import test_v350_354 as f
import test_v320_324 as s
import test_v325_329 as c
from test_v330_334 import POL
from test_v360_364 import Base
ID2='123456789013'
class MonitorBase(Base):
    def setUp(self):
        super().setUp();self.j=Path(self.tmp.name)/'monitor.db';m.initialize(self.j);self.add();self.policy=dict(POL,max_per_cycle=1)
    def frame(self,cap,review=True):
        return dict(current=cap,reviews={r['id']:dict(capture_sha256=digest(encoded(cap)),listing_id=r['id'],confirmed_active=True,lot_confirmed=True,lot=copy.deepcopy(self.l),packets=[]) for r in cap['snapshot']['rows']} if review else {},bundles={},now=f.NOW)
    def run_cycle(self,cap,review=True):return m.cycle(self.j,self.db,**self.frame(cap,review),costs=s.C,single_policy=s.P,collection_policy=c.P,alarm_policy=self.policy,max_total_cents=5000,mode='simulation')
    def pair(self,price='4',price2='5',at=f.CAP):return f.capture(f.item(price),f.item(price2,itemId='v1|'+ID2+'|0'),at=at)
    def prime(self):
        self.run_cycle(self.pair('8','8',f.OLD));return self.run_cycle(self.pair(at='2026-12-11T08:58:30Z'))
    def count(self,table):
        with closing(sqlite3.connect(self.j)) as db:return db.execute('SELECT count(*) FROM '+table).fetchone()[0]
class V365(MonitorBase):
    def test_vault_cycle(self):
        r=self.run_cycle(self.c);self.assertEqual(panel.ranking(r)[0]['valuation']['forecast']['profit_before_tax_eur'],'12.00');self.assertEqual(r['sold_vault'][f.ID]['matching_current'],3);self.assertEqual(panel.saved_report(self.j,f.CAP),r)
    def test_missing_vault_rolls_back(self):
        self.db.unlink();self.assertRaises(ValueError,self.run_cycle,self.c);self.assertEqual(self.count('cycles'),0)
    def test_mode(self):self.assertRaises(ValueError,m.cycle,self.j,self.db,**self.frame(self.c),costs=s.C,single_policy=s.P,collection_policy=c.P,alarm_policy=self.policy,max_total_cents=5000,mode='reviewed')
    def test_replay_time(self):self.run_cycle(self.c);self.assertRaises(ValueError,self.run_cycle,self.c);self.assertEqual(self.count('cycles'),1)
class V366(Base):
    def pages(self,items1,items2=None):
        plans=m.page_plans('Hot Wheels','180506',limit=2,max_pages=2);p=[dict(plan=plans[0],raw=json.dumps(dict(itemSummaries=items1,offset=0,limit=2,**({'next':'https://example.invalid'} if items2 is not None else {}))).encode(),captured_at=f.OLD)]
        if items2 is not None:p.append(dict(plan=plans[1],raw=json.dumps(dict(itemSummaries=items2,offset=2,limit=2)).encode(),captured_at=f.CAP))
        return p
    def capture(self,p):return m.capture_pages(p,f.NOW,'Hot Wheels','180506',limit=2,max_pages=2,source='synthetic_fixture')
    def test_pages(self):
        r=self.capture(self.pages([f.item()],[f.item(itemId='v1|'+ID2+'|0')]));self.assertEqual(len(r['snapshot']['rows']),2);self.assertFalse(r['has_next']);self.assertEqual(r['snapshot']['captured_at'],'2026-12-11T08:58:00+00:00')
    def test_duplicate(self):self.assertEqual(len(self.capture(self.pages([f.item()],[f.item()]))['snapshot']['rows']),1)
    def test_conflict(self):self.assertRaises(ValueError,self.capture,self.pages([f.item()],[f.item('9')]))
    def test_incomplete(self):self.assertRaises(ValueError,self.capture,self.pages([f.item()],[])[:1])
    def test_offset(self):
        p=self.pages([f.item()],[]);p[1]['raw']=b'{"itemSummaries":[],"offset":0}';self.assertRaises(ValueError,self.capture,p)
    def test_budget(self):self.assertRaises(ValueError,m.page_plans,'Hot Wheels','180506',max_pages=11)
class V367(Base):
    pages=V366.pages
    capture=V366.capture
    # Keep tests independent rather than inheriting the V366 cases below.
    def test_best_offer(self):
        r=self.capture(self.pages([f.item(buyingOptions=['BEST_OFFER','FIXED_PRICE'])]));self.assertEqual(r['snapshot']['rows'][0]['bid_cents'],400);self.assertEqual(r['snapshot']['rows'][0]['format'],'fixed')
    def test_best_offer_only(self):self.assertEqual(self.capture(self.pages([f.item(buyingOptions=['BEST_OFFER'])]))['snapshot']['rows'],[])
    def test_mixed_auction(self):self.assertEqual(self.capture(self.pages([f.item(buyingOptions=['AUCTION','FIXED_PRICE','BEST_OFFER'],currentBidPrice={'value':'2','currency':'EUR'})]))['snapshot']['rows'][0]['format'],'auction')
class V368(MonitorBase):
    def test_deferred_revalidated(self):
        r=self.prime();self.assertEqual(len(r['deferred']),1);self.assertEqual(r['proposed'][0]['id'],f.ID)
        r=self.run_cycle(self.pair());self.assertEqual(r['proposed'][0]['id'],ID2);self.assertEqual(r['proposed'][0]['event'],'deferred_revalidated');self.assertEqual(self.count('proposals'),2)
    def test_no_review_no_retry(self):self.prime();self.assertEqual(self.run_cycle(self.pair(),False)['proposed'],[])
    def test_price_increase_no_retry(self):self.prime();self.assertEqual(self.run_cycle(self.pair(price2='6'))['proposed'],[])
    def test_missing_no_retry(self):self.prime();self.assertEqual(self.run_cycle(f.capture(f.item()))['proposed'],[])
class V369(MonitorBase):
    def test_replay(self):
        frames=[self.frame(self.pair('8','8',f.OLD)),self.frame(self.pair(at='2026-12-11T08:58:30Z')),self.frame(self.pair())];r=m.replay(self.j,self.db,frames,costs=s.C,single_policy=s.P,collection_policy=c.P,alarm_policy=self.policy,max_total_cents=5000,mode='simulation');self.assertEqual([len(x['proposed']) for x in r],[0,1,1]);self.assertTrue(all(not x['notifications_sent'] and not x['live_network'] for x in r));self.assertIn('V369',m.render(r[-1]))
    def test_empty_replay(self):self.assertRaises(ValueError,m.replay,self.j,self.db,[],costs=s.C,single_policy=s.P,collection_policy=c.P,alarm_policy=self.policy,max_total_cents=5000,mode='simulation')
