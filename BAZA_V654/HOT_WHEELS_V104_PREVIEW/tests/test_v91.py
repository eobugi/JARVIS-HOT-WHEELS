import copy,json,unittest
from unittest.mock import patch
from pathlib import Path
from test_v86 import Fixture86
from test_v76 import Fixture
from test_v71 import session
from jarvis_hw import operations_v86 as ops,portfolio_sources_v87 as src,portfolio_stock_v88 as stock,portfolio_finance_v89 as finance,portfolio_event_v90 as event,portfolio_v91 as panel
from jarvis_hw.workflow import digest
from jarvis_hw.transfer import encoded
from PIL import Image

class PortfolioFixture(unittest.TestCase):
 def setUp(self):self.a=self.make(1);self.b=self.make(2)
 def make(self,n):
    f=Fixture86();self.addCleanup(f.doCleanups)
    with patch('test_v76.session',lambda **kw:session(n,chr(96+n),**kw)):Fixture.setUp(f)
    for i,r in enumerate(f.d['rows']):Image.new('RGB',(20,20),(i*100,n*30,50)).save(r['photos'][0])
    _,_,f.b,_=f.batch(2)
    f.ledger=dict(schema='jarvis-operations-v86',base_sha256=digest(encoded(json.loads((f.b/'manifest.json').read_text()))),as_of='2026-12-15',confirmed=True,events=[])
    return f
 def specs(self):
    rows=[]
    for key,f in [('A',self.a),('B',self.b)]:
        out=f.root/'ops';ops.export(f.inbox,f.b,f.ledger,out);rows.append(dict(id=key,receipt=str(f.inbox),batch=str(f.b),operations=str(out)))
    return rows
 def ordered_b(self):
    self.b.ordered()
    for i,e in enumerate(self.b.ledger['events'][:2]):e['url']='https://www.ebay.de/itm/'+str(123456789100+i)
    o=self.b.ledger['events'][-1];o['order_id']='O2'
    for i,r in enumerate(o['lines']):r['line_id']='B'+str(i);r['listing_id']=str(123456789100+i)

class V87(PortfolioFixture):
 def test_verified_sources(self):
    s=self.specs();a=src.load(s);self.assertEqual([x['id'] for x in a],['A','B']);self.assertEqual(src.binding(a),src.binding(src.load(s[::-1])))
 def test_repeated_directory(self):
    s=self.specs();s[1]['receipt']=s[0]['receipt']
    with self.assertRaises(ValueError):src.load(s)
 def test_colliding_listings_and_orders(self):
    self.a.ordered();self.b.ordered()
    with self.assertRaisesRegex(ValueError,'Cross-collection collisions'):src.load(self.specs())
 def test_mixed_dates(self):
    self.b.ledger['as_of']='2026-12-16'
    with self.assertRaisesRegex(ValueError,'same report date'):src.load(self.specs())
 def test_tampered_source(self):
    s=self.specs();p=Path(s[1]['operations']);r=json.loads((p/'report.json').read_text());r['recorded_profit_before_tax_eur']='100';(p/'report.json').write_text(json.dumps(r));self.b.rehash(p,'report.json')
    with self.assertRaises(ValueError):src.load(s)
 def test_collision_categories(self):
    s=src.load(self.specs())
    for k in ('lot_id','purchase_listing_id','receipt_sha256','photos'):
        t=copy.deepcopy(s);t[1][k]=t[0][k]
        with self.subTest(k=k),self.assertRaises(ValueError):src.validate(t)
    t=copy.deepcopy(s);t[1]['report']['inventory'][0]['sku']=t[0]['report']['inventory'][0]['sku']
    with self.assertRaisesRegex(ValueError,'sku'):src.validate(t)

class V88(PortfolioFixture):
 def test_stock_all(self):
    v=stock.view(src.load(self.specs()));self.assertEqual(v['active_count'],4);self.assertEqual(v['remaining_cost_eur'],'18.02')
 def test_search_and_pick(self):
    self.a.location();self.a.ordered();v=stock.view(src.load(self.specs()));self.assertEqual(v['pending_count'],2);self.assertEqual(v['pick_queue'][0]['location'],'A 01');self.assertEqual(len(stock.search(v,collection='B')),2);self.assertEqual(v['unlocated_pending'],1)
 def test_hold(self):
    self.a.ordered();self.a.adjust();v=stock.view(src.load(self.specs()));self.assertEqual(len(v['holds']),1);self.assertEqual(v['pending_count'],1)
 def test_return_stock(self):
    self.a.sent();self.a.adjust();self.a.returned();v=stock.view(src.load(self.specs()));self.assertEqual(v['active_count'],3);self.assertEqual(v['remaining_cost_eur'],'13.52');self.assertEqual(len(stock.search(v,query='RETURN1')),1)

class V89(PortfolioFixture):
 def test_two_sales(self):
    self.a.ordered();self.ordered_b();r=finance.consolidate(src.load(self.specs()));self.assertEqual(r['recorded_profit_before_tax_eur'],'17.98');self.assertEqual(r['purchases_eur'],'18.02');self.assertEqual(r['monthly'][0]['sales_count'],4)
 def test_cross_month_return(self):
    self.a.sent();self.a.adjust();self.a.returned();self.a.ledger['events'][-2]['on']='2027-01-01';self.a.ledger['events'][-1]['on']='2027-01-02';self.a.ledger['as_of']=self.b.ledger['as_of']='2027-01-03';r=finance.consolidate(src.load(self.specs()));self.assertEqual([x['result_eur'] for x in r['monthly']],['8.99','-6.49']);self.assertEqual(r['recorded_profit_before_tax_eur'],'2.50');self.assertTrue(r['monthly'][1]['partial_coverage'])
 def test_no_sales(self):
    r=finance.consolidate(src.load(self.specs()));self.assertEqual(r['recorded_profit_before_tax_eur'],'0.00');self.assertFalse(r['bank_reconciled']);self.assertEqual(r['remaining_inventory_cost_eur'],'18.02')
 def test_inconsistent_month(self):
    s=src.load(self.specs());s[0]['report']['monthly'][0]['result_eur']='1.00'
    with self.assertRaises(ValueError):finance.consolidate(s)

class V90(PortfolioFixture):
 def move(self):return dict(self.a.e('storage',event_id='S1',skus=[self.a.skus[0]],location='A 01'),on='2026-12-15',confirmed=False)
 def test_preview_not_applied(self):
    s=self.specs();d=event.prepare(s,'A',self.move());r=event.preview(s,d,confirmation='CONFIRM_LOCAL_REPLAY');self.assertEqual(r['report']['storage']['active'][0]['location'],'A 01');self.assertFalse(r['applied']);self.assertEqual(src.load(s)[0]['report']['storage']['active'][0]['location'],'')
 def test_no_confirmation(self):
    s=self.specs();d=event.prepare(s,'A',self.move())
    with self.assertRaises(ValueError):event.preview(s,d)
 def test_stale(self):
    s=self.specs();d=event.prepare(s,'A',self.move());d['portfolio_sha256']='0'*64
    with self.assertRaises(ValueError):event.preview(s,d,confirmation='CONFIRM_LOCAL_REPLAY')
 def test_wrong_date(self):
    s=self.specs();e=self.move();e['on']='2026-12-14'
    with self.assertRaises(ValueError):event.prepare(s,'A',e)
 def test_cross_collection_listing(self):
    self.b.listed();s=self.specs();e=dict(self.a.e('listing',sku=self.a.skus[0],url=self.b.ledger['events'][0]['url']),on='2026-12-15',confirmed=False);d=event.prepare(s,'A',e)
    with self.assertRaisesRegex(ValueError,'Cross-collection collisions'):event.preview(s,d,confirmation='CONFIRM_LOCAL_REPLAY')

 def test_unconfirmed_only(self):
    s=self.specs();e=self.move();e['confirmed']=True
    with self.assertRaises(ValueError):event.prepare(s,'A',e)

class V91(PortfolioFixture):
 def test_export_verified(self):
    self.a.ordered();self.ordered_b();s=self.specs();out=self.a.root/'portfolio';r=panel.export(s,out);self.assertEqual(r,panel.verify_export(s[::-1],out));self.assertIn('17.98',(out/'report.html').read_text());self.assertFalse(r['remote_actions'])
 def test_tampered_report(self):
    s=self.specs();out=self.a.root/'portfolio';r=panel.export(s,out);r['finance']['recorded_profit_before_tax_eur']='1000.00';(out/'report.json').write_text(json.dumps(r));self.a.rehash(out,'report.json')
    with self.assertRaises(ValueError):panel.verify_export(s,out)
 def test_collision_no_export(self):
    self.a.ordered();self.b.ordered();s=self.specs();out=self.a.root/'portfolio'
    with self.assertRaises(ValueError):panel.export(s,out)
    self.assertFalse(out.exists())
 def test_html_escape(self):
    r=panel.build(self.specs());r['stock']['active'][0]['name']='<script>alert(1)</script>';page=panel.render(r);self.assertNotIn('<script>',page);self.assertIn('&lt;script&gt;',page)

 def test_return_and_orders_in_panel(self):
    self.a.cancelled();r=panel.build(self.specs());self.assertEqual(len(r['sales']),2);self.assertEqual(len(r['cancellations']),1);self.assertIn('CANCEL1',panel.render(r));self.assertIn('Sprzedaż i zwroty',panel.render(r))
