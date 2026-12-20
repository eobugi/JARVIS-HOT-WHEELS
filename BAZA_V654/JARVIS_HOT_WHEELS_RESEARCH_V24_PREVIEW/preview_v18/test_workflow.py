import unittest,tempfile,copy,json
from pathlib import Path
from preview_v17.test_workflow import image,fake,decision
from preview_v17.cli import run_scan
from preview_v18 import workflow as w
from app.profit import Costs
from test_research_portfolio import real_scope,DAY

def resolve(r,**kw):
    r.update(dict(status='distinct',casting='Toyota Land Cruiser 80',series='HW Hot Trucks',year='2021',code='GRX22',variant='7/10',color='grey',package='sealed',condition='new',evidence='Manual fixture, not physical proof')|kw)
    return r
class Case(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
        p=self.root/'a.png';p.write_bytes(image());out=self.root/'out';s=run_scan([p],out,development=True,recognizer=fake);self.folder=out/s[0]['folder'];r=json.loads((self.folder/'scan.json').read_text());(self.folder/'review.csv').write_text(decision(r));self.lot=w.intake([self.folder],100);self.row=self.lot['rows'][0];self.sku=self.row['id']
    def rep(self):return w.report(self.lot,self.sku,real_scope(),['2','10'],True)
class Intake(Case):
    def test_source_and_name(self):self.assertEqual(self.row['reviewed_name'],'Ford GT40');self.assertEqual(w.validate_lot(self.lot),[]);self.assertTrue(w.verify_sources(self.lot,[self.folder]))
    def test_changed_scan(self):
        p=self.folder/'scan.json';p.write_text('{}')
        with self.assertRaises(ValueError):w.intake([self.folder],100)
    def test_changed_decisions(self):
        (self.folder/'review.csv').write_text((self.folder/'review.csv').read_text().replace('Odczyt ze zdjęcia','Nowa notatka'))
        with self.assertRaises(ValueError):w.verify_sources(self.lot,[self.folder])
    def test_duplicate_photo(self):
        with self.assertRaises(ValueError):w.intake([self.folder,self.folder],100)
    def test_remove_row(self):
        self.lot['rows']=[]
        with self.assertRaises(ValueError):w.verify_sources(self.lot,[self.folder])
class Ledger(Case):
    def add(self,n):
        for i in range(2,n+1):
            x=copy.deepcopy(self.row);x['id']=x['photo'][:16]+f'-M{i:04d}';x['name_decision']='manual';self.lot['rows'].append(x)
    def test_78_rows(self):
        self.add(78);self.assertEqual(len(self.lot['rows']),78);self.assertEqual(w.validate_lot(self.lot),[])
    def test_duplicate_disposition(self):
        self.add(2);resolve(self.row);self.lot['rows'][1].update(status='duplicate',duplicate_of=self.sku,evidence='same physical car');self.assertEqual(len(w.validate_lot(self.lot)),1)
    def test_bad_duplicate(self):
        self.add(2);self.lot['rows'][1].update(status='duplicate',duplicate_of=self.sku,evidence='same physical car')
        with self.assertRaises(ValueError):w.validate_lot(self.lot)
    def test_count_bound(self):
        self.add(2);self.lot['declared_quantity']=1
        for x in self.lot['rows']:resolve(x)
        with self.assertRaises(ValueError):w.validate_lot(self.lot)
    def test_queue_exact(self):
        self.add(3)
        for x in self.lot['rows']:resolve(x)
        self.lot['rows'][2]['color']='white';q=w.queue(self.lot);self.assertEqual(sorted(x['quantity'] for x in q),[1,2]);self.assertTrue(all('GRX22' in x['query'] for x in q))
class Variants(Case):
    def test_missing_field(self):
        resolve(self.row,color='')
        with self.assertRaises(ValueError):w.validate_lot(self.lot)
    def test_options_do_not_confirm(self):
        self.row['casting']="'82 Toyota Supra";r=w.variant_options(self.lot)[0];self.assertTrue(r['options']);self.assertFalse(r['confirmed']);self.assertFalse(r['options'][0]['confirmed']);self.assertEqual(self.row['code'],'')
    def test_conflict(self):
        self.row.update(casting="'82 Toyota Supra",year='2000');r=w.variant_options(self.lot)[0];self.assertTrue(all('year' in x['conflicts'] for x in r['options']))
    def test_pending_not_queued(self):self.assertEqual(w.queue(self.lot),[])
class Research(Case):
    def setUp(self):super().setUp();resolve(self.row)
    def test_existing_rows(self):r=self.rep();self.assertEqual(r['review']['weighted_mean_item_eur'],'4.53');self.assertFalse(r['review']['verified'])
    def test_confirmation(self):
        with self.assertRaises(ValueError):w.report(self.lot,self.sku,real_scope(),['2','10'],False)
    def test_replay_changed(self):
        r=self.rep();r['review']['weighted_mean_item_eur']='1000.00'
        with self.assertRaises(ValueError):w.valuation(self.lot,[r],DAY)
    def test_identity_change(self):
        r=self.rep();self.row['color']='white'
        with self.assertRaises(ValueError):w.valuation(self.lot,[r],DAY)
    def test_duplicate_reports(self):r=self.rep();self.assertEqual(w.valuation(self.lot,[r,r],DAY)['priced'],0)
    def test_stale(self):self.assertEqual(w.valuation(self.lot,[self.rep()],'2026-12-20')['priced'],0)
class Forecast(Case):
    def setUp(self):super().setUp();resolve(self.row);self.costs=Costs('25','5','0','10','0','.30','0','0')
    def run_forecast(self,rs):return w.forecast(self.lot,rs,DAY,self.costs,90,'100','0')
    def test_partial(self):
        r=self.run_forecast([self.rep()]);self.assertEqual(r['coverage']['unpriced_quantity'],99);self.assertIsNone(r['full_ceiling_eur']);self.assertEqual(str(r['forecast']['gross_eur']),'4.53');self.assertTrue(r['coverage']['contains_mock_ocr'])
    def test_zero_prices(self):r=self.run_forecast([]);self.assertIsNone(r['partial_ceiling_eur']);self.assertIsNone(r['full_ceiling_eur']);self.assertEqual(str(r['forecast']['profit_before_tax_eur']),'-30.00')
    def test_complete(self):
        self.lot['declared_quantity']=1;r=w.forecast(self.lot,[self.rep()],DAY,Costs('0','0','0','0','0','0','0','0'),90,'100','0');self.assertTrue(r['coverage']['complete']);self.assertEqual(str(r['full_ceiling_eur']),'4.53');self.assertFalse(r['coverage']['physical_count_confirmed'])
    def test_discount(self):r=w.forecast(self.lot,[self.rep()],DAY,self.costs,90,'100','20');self.assertEqual(str(r['forecast']['gross_eur']),'3.62')
