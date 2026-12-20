import json,tempfile,unittest
from pathlib import Path
from dataclasses import replace
from app.catalog import Car
from app.ui import Data,UI
from app.product_research_review import reviewed,export_report
from app.research_portfolio import scope,portfolio,export_csv
from test_product_research_clip import LAND,CHEVY,sample

DAY='2026-12-08'
def real_scope(rows=LAND,filters=True,query='Hot Wheels Toyota Land Cruiser 80'):
    return sample(rows,filters).replace('ebay.de\n','ebay.de\n'+query+'\nLetzte 90 Tage\n',1).replace('VerkauftAktiv\n','VerkauftAktiv\n9. Sept. 2026 – 8. Dez. 2026\n',1)
class PortfolioTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();p=Path(self.tmp.name);self.d=Data(p/'db',p/'photos')
        self.car=Car('HW1','Toyota szara','Toyota Land Cruiser 80','Hot Wheels','HW Hot Trucks','2021','GRX22','7/10','grey','sealed','new',(),'test','confirmed')
        self.d.catalog.add_many([self.car,replace(self.car,sku='HW2'),replace(self.car,sku='HW3',color='white'),replace(self.car,sku='HW4',confidence='tentative')])
    def tearDown(self):self.d.close();self.tmp.cleanup()
    def report(self,txt=None,selected=('2','10'),car=None):return export_report(reviewed(txt or real_scope(),'GRX22',car or self.car,list(selected),True))
    def plan(self,blobs=None,skus=('HW1','HW2','HW3','HW4'),when=DAY,confirmed=True):return portfolio(self.d.catalog,list(skus),blobs or [self.report()],when,confirmed)
    def test_scope(self):
        self.assertEqual(scope(real_scope()),dict(marketplace='ebay.de',query='Hot Wheels Toyota Land Cruiser 80',period_start='2026-09-09',period_end=DAY))
    def test_scope_old(self):self.assertEqual(scope(sample())['period_end'],'')
    def test_scope_ambiguous(self):self.assertEqual(scope(real_scope().replace('9. Sept. 2026 – 8. Dez. 2026','9. Sept. 2026 – 8. Dez. 2026\n1. Okt. 2026 – 8. Dez. 2026'))['period_end'],'')
    def test_share_only_exact(self):
        r=self.plan();self.assertEqual([x['estimate'] for x in r['rows']],['4.53','4.53',None,None]);self.assertEqual(r['subtotal'],'9.06');self.assertEqual(r['priced'],2);self.assertFalse(r['complete']);self.assertFalse(r['approved_for_pricing'])
    def test_all_covered(self):self.assertTrue(self.plan(skus=('HW1','HW2'))['complete'])
    def test_missing_de(self):self.assertEqual(self.plan([self.report(real_scope(filters=False))])['priced'],0)
    def test_missing_period(self):self.assertEqual(self.plan([self.report(sample())])['priced'],0)
    def test_stale(self):self.assertEqual(self.plan(when='2026-12-20')['priced'],0)
    def test_duplicates(self):self.assertEqual(self.plan([self.report(),self.report()])['priced'],0)
    def test_one_row(self):self.assertEqual(self.plan([self.report(selected=('2',))])['priced'],0)
    def test_tampering(self):
        x=json.loads(self.report());x['weighted_mean_item_eur']='1000.00'
        with self.assertRaises(ValueError):self.plan([json.dumps(x).encode()])
    def test_reject_modified(self):
        x=json.loads(self.report());x['rows'][0]['title']='Hot Wheels Real Riders Umbau Toyota Land Cruiser 80 GRX22';self.assertEqual(self.plan([json.dumps(x).encode()])['priced'],0)
    def test_confirm(self):
        with self.assertRaises(ValueError):self.plan(confirmed=False)
    def test_csv_and_ui(self):
        ui=UI(self.d,'x');self.assertIn('wycena kolekcji z raportów',ui.page('/market-research').decode());f={'skus':['HW1\nHW2\nHW3'],'as_of':[DAY],'confirmed':['yes']};p,m,h=ui.action('product-research-portfolio',f,[self.report()]);self.assertIn('9.06',h);self.assertIn('Brak pełnej wartości',h);self.assertFalse(self.d.comps.all());f['csv']=['yes'];self.assertEqual(ui.action('product-research-portfolio',f,[self.report()])[0],'download-research');self.assertIn('4.53',export_csv(self.plan()).decode('utf-8-sig'))
    def test_chevy_scope(self):
        self.assertEqual(scope(real_scope(CHEVY,False,'Hot Wheels Bel Air Gasser 2014'))['query'],'Hot Wheels Bel Air Gasser 2014')
