import json,tempfile,unittest,sqlite3,copy
from pathlib import Path
from urllib.parse import urlsplit,parse_qs
from jarvis_hw import market_data_v364 as m, fresh_valuation_v319 as fresh, market_panel_v359 as panel
import test_v350_354 as f
import test_v320_324 as s
import test_v325_329 as c
from test_v330_334 import POL
from test_v61 import lot,row,csv_rows
class Base(f.Base):
    def setUp(self):
        super().setUp();self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.db=Path(self.tmp.name)/'sales.db';m.initialize(self.db,mode='simulation')
    def add(self,rows=None,**kw):return m.ingest(self.db,self.l,csv_rows(rows or [row(i,item_eur='20',sold_date='2026-12-10') for i in (1,2,3)]),'2026-12-11',mode='simulation',**dict({'reviewed':True},**kw))
    def read(self,day='2026-12-11',**kw):return m.packets_for(self.db,self.l,day,mode='simulation',**kw)
class V360(Base):
    def test_import(self):self.assertEqual(self.add()['added'],3)
    def test_explicit(self):self.assertRaises(ValueError,self.add,reviewed=False)
    def test_mode(self):self.assertRaises(ValueError,m.packets_for,self.db,self.l,'2026-12-11',mode='reviewed')
    def test_missing(self):self.db.unlink();self.assertRaises(ValueError,self.read);self.assertFalse(self.db.exists())
class V361(Base):
    def test_idempotent(self):self.add();self.assertEqual(self.add()['duplicates'],3);self.assertEqual(self.read()[1]['matching_current'],3)
    def test_conflict_atomic(self):self.add();self.assertRaises(ValueError,self.add,[row(4),row(1,item_eur='50')]);self.assertEqual(self.read()[1]['matching_current'],3)
    def test_remap(self):self.add();l=copy.deepcopy(self.l);l['rows'][0]['id']='a'*16+'-L0002';p,_=m.packets_for(self.db,l,'2026-12-11',mode='simulation');self.assertEqual(fresh.coverage(l,p,'2026-12-11')['priced'],1)
    def test_variant(self):self.add();self.l['rows'][0]['color']='blue';self.assertEqual(self.read()[1]['matching_current'],0)
class V362(Base):
    def test_expiry(self):self.add();self.assertEqual(self.read('2027-01-11')[1]['historical_excluded'],3);self.assertEqual(self.read('2027-01-11')[0],[])
    def test_future(self):self.add();self.assertEqual(self.read('2026-12-10')[1]['future_evidence_excluded'],3)
    def test_own_listing(self):self.add();self.assertEqual(self.read(purchase_id='123456780001')[1]['matching_current'],2)
    def test_tamper(self):
        self.add()
        from contextlib import closing
        with closing(sqlite3.connect(self.db)) as db,db:db.execute("UPDATE evidence SET fingerprint='bad'")
        self.assertRaises(ValueError,self.read)
    def test_coverage(self):self.add();p,_=self.read();self.assertEqual(fresh.coverage(self.l,p,'2026-12-11')['rows'][0]['basis'],'recent_7')
class V363(Base):
    def test_request(self):
        p=m.browse_plan('Hot Wheels Sammlung','180506');q=parse_qs(urlsplit(p['url']).query);self.assertEqual(q['filter'],['buyingOptions:{AUCTION|FIXED_PRICE},deliveryCountry:DE']);self.assertFalse(p['network_used']);self.assertNotIn('Authorization',p['headers'])
    def test_page(self):self.assertRaises(ValueError,m.browse_plan,'Hot Wheels','180506',offset=1)
    def test_capture(self):
        p=m.browse_plan('Hot Wheels','180506');r=m.capture_response(json.dumps({'itemSummaries':[f.item()]}).encode(),f.CAP,f.NOW,p,source='synthetic_fixture');self.assertEqual(r['snapshot']['rows'][0]['format'],'fixed');self.assertEqual(r['scope'],p['scope'])
    def test_tampered_plan(self):
        p=m.browse_plan('Hot Wheels','180506');p['url']='https://example.com';self.assertRaises(ValueError,m.capture_response,b'{}',f.CAP,f.NOW,p,source='synthetic_fixture')
class V364(Base):
    def run_report(self,mode='simulation',direct=False):
        e=self.reviews();e[f.ID]['packets']=[self.p] if direct else [];return m.build(self.db,self.c,None,e,{},f.NOW,s.C,s.P,c.P,POL,5000,mode=mode)
    def test_rank(self):self.add();r=self.run_report();self.assertEqual(panel.ranking(r)[0]['valuation']['forecast']['profit_before_tax_eur'],'12.00');self.assertIn('V364',m.render(r));self.assertFalse(r['notifications_sent'])
    def test_empty(self):self.assertEqual(panel.ranking(self.run_report()),[])
    def test_no_mix(self):self.assertRaises(ValueError,self.run_report,direct=True);self.assertRaises(ValueError,self.run_report,mode='reviewed')

    def test_panel_cli(self):
        self.add();d=Path(self.tmp.name);e=self.reviews();e[f.ID]['packets']=[];out=d/'panel.html'
        args=['panel','--vault',str(self.db),'--mode','simulation','--now',f.NOW,'--max-total-cents','5000','--html',str(out)]
        for k,v in [('current',self.c),('reviews',e),('bundles',{}),('costs',s.C),('single-policy',s.P),('collection-policy',c.P),('alarm-policy',POL)]:
            p=d/(k+'.json');p.write_text(json.dumps(v));args+=['--'+k,str(p)]
        m.main(args);self.assertIn('12.00 EUR',out.read_text());self.assertRaises(FileExistsError,m.main,args)
    def test_missing_empty(self):
        self.db.unlink();self.assertRaises(ValueError,m.build,self.db,self.c,None,{}, {},f.NOW,s.C,s.P,c.P,POL,5000,mode='simulation')
