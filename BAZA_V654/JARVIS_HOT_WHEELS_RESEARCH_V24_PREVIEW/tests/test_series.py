import unittest,tempfile,sqlite3,json,subprocess,sys
from pathlib import Path
from dataclasses import replace,asdict
from decimal import Decimal as D
from urllib.parse import urlsplit,parse_qs
from app.catalog import Car,Catalog
from app.profit import Costs,evaluate,scenarios
from app.search import Lot,ebay_url,collection_links
from app.comps import Comp,Comparisons
from app.panel import assess,rank

def car(**kw):
    x=dict(sku='A',name='FIKCYJNY A',casting='TEST CASTING',manufacturer='TEST',series='TEST',year='2025',product_code='TEST01',variant='V1',color='red',package_condition='sealed',car_condition='new',photos=['test.jpg'],source='synthetic',confidence='confirmed');x.update(kw);return Car(**x)
def costs(**kw):
    x=dict(purchase='20',inbound='5',other='2',fee_percent='10',fee_fixed_per_order='0.30',packing_per_order='0.50',outbound_per_order='2',target_profit='5');x.update(kw);return Costs(**x)
def comp(c,i=1,**kw):
    x=dict(record_id=str(i),sku=c.sku,match_key=c.match_key(),kind='sold',item_price=str(8+i),shipping='2',currency='EUR',event_date='2026-12-01',source_url=f'https://www.ebay.de/itm/TEST{i}',evidence='synthetic',source_note='FIKCYJNE');x.update(kw);return Comp(**x)
def lot(**kw):
    x=dict(lot_id='L',title='TEST',url='https://www.ebay.de/itm/TESTLOT',observed_on='2026-12-07',purchase='20',inbound='5',quantity=3,items={'A':3});x.update(kw);return Lot(**x)
class DBCase(unittest.TestCase):
    def setUp(self): self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name);self.c=Catalog(self.root/'a.db');self.addCleanup(self.tmp.cleanup);self.addCleanup(self.c.close)
class Test01(DBCase):
    def test_roundtrip(self):
        self.c.add_many([car()]);self.assertEqual(self.c.get('A'),car())
    def test_variants(self):
        a,b=car(),car(sku='B',variant='V2');self.c.add_many([a,b]);self.assertNotEqual(a.match_key(),b.match_key());self.assertEqual(len(self.c.all()),2)
    def test_duplicate_atomic(self):
        self.c.add_many([car()]);
        with self.assertRaises(sqlite3.IntegrityError): self.c.add_many([car(sku='B'),car()])
        self.assertEqual(len(self.c.all()),1)
    def test_json_roundtrip(self):
        self.c.add_many([car()]);p=self.root/'a.json';self.c.export_file(p);other=Catalog(':memory:');self.addCleanup(other.close);self.assertEqual(other.import_file(p),1);self.assertEqual(other.all(),self.c.all())
    def test_csv_roundtrip(self):
        self.c.add_many([car()]);p=self.root/'a.csv';self.c.export_file(p);other=Catalog(':memory:');self.addCleanup(other.close);other.import_file(p);self.assertEqual(other.all(),self.c.all())
    def test_confirmed_requires_fields(self):
        with self.assertRaises(ValueError): car(variant='')
    def test_tentative_cannot_match(self):
        with self.assertRaises(ValueError): car(confidence='tentative').match_key()
    def test_export_no_overwrite(self):
        p=self.root/'a.json';p.write_text('safe');
        with self.assertRaises(FileExistsError): self.c.export_file(p)
        self.assertEqual(p.read_text(),'safe')
    def test_csv_formula(self):
        self.c.add_many([car(name='=FORMULA()')]);
        with self.assertRaises(ValueError): self.c.export_file(self.root/'a.csv')
class Test02(unittest.TestCase):
    def test_profit(self):
        r=evaluate(costs(),['20','30'],30);self.assertEqual(r['gross_eur'],D('50'));self.assertEqual(r['fee_eur'],D('5.60'));self.assertEqual(r['profit_before_tax_eur'],D('12.40'));self.assertEqual(r['max_purchase_eur'],D('27.40'))
    def test_actual_label(self): self.assertEqual(evaluate(costs(),['5'],1,'actual')['kind'],'actual')
    def test_round_up(self): self.assertEqual(evaluate(costs(fee_percent='1',fee_fixed_per_order='0'),['0.01'],1)['fee_eur'],D('.01'))
    def test_invalid_money(self):
        for v in ('NaN','-1','1.001',1.2):
            with self.subTest(v=v),self.assertRaises(ValueError): costs(purchase=v)
    def test_invalid_rate(self):
        with self.assertRaises(ValueError): costs(fee_percent='100')
    def test_no_sales(self):
        r=evaluate(costs(),[],30);self.assertEqual(r['profit_before_tax_eur'],D('-27'));self.assertIsNone(r['max_purchase_eur']);self.assertIsNone(r['break_even_gross_conservative_eur'])
    def test_scenario(self): self.assertLess(scenarios(costs(),['5'],['10'],30)['conservative']['profit_before_tax_eur'],0)
    def test_reversed(self):
        with self.assertRaises(ValueError): scenarios(costs(),['10'],['5'],30)
class Test03(unittest.TestCase):
    def test_search_terms(self): self.assertIn('Hot Wheels Sammlungsauflösung',collection_links())
    def test_url(self):
        p=urlsplit(ebay_url('Hot Wheels & ä',True,'100'));q=parse_qs(p.query);self.assertEqual(p.hostname,'www.ebay.de');self.assertEqual(q['_nkw'],['Hot Wheels & ä']);self.assertEqual(q['LH_Sold'],['1']);self.assertEqual(q['_udhi'],['100.00'])
    def test_active(self): self.assertNotIn('LH_Sold',ebay_url('Hot Wheels'))
    def test_bad_url(self):
        with self.assertRaises(ValueError): lot(url='https://www.ebay.de.evil.test/itm/1')
    def test_bad_quantity(self):
        with self.assertRaises(ValueError): lot(items={'A':4})
    def test_partial_lot(self): self.assertEqual(lot(items={}).quantity,3)
class Test04(DBCase):
    def setUp(self): super().setUp();self.a=car();self.c.add_many([self.a]);self.cs=Comparisons(self.c)
    def test_separate_types(self):
        self.cs.add_many([comp(self.a),comp(self.a,2,kind='active',item_price='100'),comp(self.a,3,kind='ended_unsold',item_price='99')]);r=self.cs.summarize('A','2026-12-07',synthetic=True);self.assertEqual(r['sold']['median_item_eur'],D('9'));self.assertEqual(r['active']['median_item_eur'],D('100'));self.assertEqual(r['ended_unsold']['count'],1);self.assertEqual(r['sold']['median_total_eur'],D('11'))
    def test_unconfirmed_price(self):
        with self.assertRaises(ValueError): comp(self.a,evidence='manual_listing')
    def test_unknown_price(self):
        self.cs.add_many([comp(self.a,kind='sold_price_unknown',item_price='',shipping='')]);r=self.cs.summarize('A','2026-12-07',synthetic=True);self.assertEqual(r['sold_price_unknown']['count'],1);self.assertIsNone(r['sold']['median_item_eur'])
    def test_wrong_variant(self):
        with self.assertRaises(ValueError): self.cs.add_many([comp(self.a,match_key=car(variant='V2').match_key())])
    def test_duplicate_listing_new_record(self):
        self.cs.add_many([comp(self.a)])
        with self.assertRaises(ValueError): self.cs.add_many([comp(self.a,2,source_url='https://www.ebay.de/itm/TEST1?x=y')])
    def test_currency(self):
        with self.assertRaises(ValueError): comp(self.a,currency='USD')
    def test_stale_future(self):
        self.cs.add_many([comp(self.a,event_date='2025-01-01'),comp(self.a,2,event_date='2026-12-08')]);r=self.cs.summarize('A','2026-12-07',synthetic=True);self.assertEqual(r['sold']['count'],0);self.assertEqual(len(r['excluded']),2)
    def test_synthetic_excluded(self):
        self.cs.add_many([comp(self.a)]);self.assertEqual(self.cs.summarize('A','2026-12-07')['sold']['count'],0)
    def test_duplicate(self):
        self.cs.add_many([comp(self.a)]);
        with self.assertRaises((sqlite3.IntegrityError,ValueError)): self.cs.add_many([comp(self.a)])
class Test05(DBCase):
    def setUp(self): super().setUp();self.a=car();self.c.add_many([self.a]);self.cs=Comparisons(self.c);self.cs.add_many([comp(self.a,i) for i in (1,2,3)])
    def check(self,l,**kw): return assess(l,self.c,self.cs,costs(),'2026-12-07',30,synthetic=True,**kw)
    def test_panel(self):
        r=self.check(lot());self.assertEqual(r['status'],'REVIEW_REQUIRED');self.assertEqual(r['forecast']['conservative']['gross_eur'],D('27'));self.assertEqual(r['priced_quantity'],3)
    def test_partial(self): self.assertIsNone(self.check(lot(quantity=4))['forecast'])
    def test_min_samples(self): self.assertIsNone(self.check(lot(),min_sold=4)['forecast'])
    def test_rank(self):
        a=self.check(lot());b=self.check(lot(lot_id='B',purchase='10'));c=self.check(lot(lot_id='C',quantity=4));r=rank([a,b,c]);self.assertEqual([x['lot_id'] for x in r['ranked']],['B','L']);self.assertEqual(r['unranked'][0]['lot_id'],'C')
    def test_missing_sku(self): self.assertIsNone(self.check(lot(items={'UNKNOWN':3}))['forecast'])
    def test_stale_lot(self): self.assertIsNone(self.check(lot(observed_on='2025-01-01'))['forecast'])
    def test_duplicate_lot(self):
        a=self.check(lot());
        with self.assertRaises(ValueError): rank([a,a])
    def test_html_report(self):
        from app.report import write_report
        p=self.root/'report.html'; write_report(rank([self.check(lot(lot_id='<script>'))]),p)
        text=p.read_text();self.assertIn('&lt;script&gt;',text);self.assertNotIn('<script>',text);self.assertIn('DEMO',text)
        with self.assertRaises(FileExistsError): write_report(rank([]),p)
    def test_cli_pipeline(self):
        def write(name,obj): p=self.root/name;p.write_text(json.dumps(obj));return str(p)
        def cli(*args):
            r=subprocess.run([sys.executable,'-m','app.cli','--db',str(self.root/'cli.db'),*args],capture_output=True,text=True);self.assertEqual(r.returncode,0,r.stderr);return json.loads(r.stdout)
        cli('import-cars',write('cars.json',[asdict(self.a)]));cli('import-comps',write('comps.json',[asdict(comp(self.a,i)) for i in (1,2,3)]));cf=write('costs.json',{k:str(v) for k,v in asdict(costs()).items()});lf=write('lot.json',asdict(lot()));r=cli('rank',cf,lf,'--as-of','2026-12-07','--days','30','--synthetic');self.assertEqual(r['ranked'][0]['status'],'REVIEW_REQUIRED')
if __name__=='__main__': unittest.main()
