import json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from app import unowned_lot as u
from app.profit import Costs
from app.ui import Data,UI
from test_research_portfolio import real_scope,DAY


def row(i,source='a',model='Toyota Land Cruiser 80'):
    return dict(source_sha256=source*64,region=f'R01C{i:02}.png',model=model,series='HW Hot Trucks' if model else '',candidate_codes='GRX22' if model else '')

def lot():return u.draft([row(1),row(2),row(3,'b'),row(4,'b','')])

def resolve(x,**kw):
    x.update(dict(status='distinct',casting='Toyota Land Cruiser 80',series='HW Hot Trucks',year='2021',code='GRX22',variant='7/10',color='grey',package='sealed',condition='new',evidence='Manual fixture, not physical proof')|kw)
    return x

class V6(unittest.TestCase):
    def setUp(self):self.lot=lot();resolve(self.lot['rows'][0]);resolve(self.lot['rows'][1]);self.sku=self.lot['rows'][0]['id'];self.raw=real_scope()
    def report(self,sku=None,raw=None,selected=None):return u.encode(u.report(self.lot,sku or self.sku,raw or self.raw,selected or ['2','10'],True))
    def val(self,blobs=None,asof=DAY):return u.valuation(self.lot,[self.report()] if blobs is None else blobs,asof,True)
    def test_draft_keeps_every_region(self):
        x=lot();self.assertEqual(len(x['rows']),4);self.assertEqual(u.validate(x),[]);self.assertEqual(x['rows'][0]['code'],'');self.assertEqual(x['rows'][3]['casting'],'')
    def test_duplicate_region_rejected(self):
        with self.assertRaises(ValueError):u.draft([row(1),row(1)])
    def test_incomplete_cannot_be_distinct(self):
        self.lot['rows'][1]['color']=''
        with self.assertRaises(ValueError):u.validate(self.lot)
    def test_duplicate_resolution(self):
        self.lot['rows'][2].update(status='duplicate',duplicate_of=self.sku,evidence='Same physical car, manually reviewed');self.assertEqual(len(u.validate(self.lot)),2);self.assertEqual(self.val()['excluded'],1)
    def test_invalid_duplicate_chain(self):
        self.lot['rows'][2].update(status='duplicate',duplicate_of=self.lot['rows'][3]['id'],evidence='check')
        with self.assertRaises(ValueError):u.validate(self.lot)
    def test_queue_exact(self):
        q=u.queue(self.lot,True);self.assertEqual(len(q),1);self.assertEqual(q[0]['quantity'],2);self.assertEqual(q[0]['query'],'Hot Wheels GRX22');self.assertIn('ebay.de',q[0]['active'])
        self.lot['rows'][1]['package']='damaged';self.assertEqual(len(u.queue(self.lot,True)),2)
    def test_queue_confirm(self):
        with self.assertRaises(ValueError):u.queue(self.lot,False)
    def test_real_sample(self):
        r=self.val();self.assertEqual(r['subtotal'],'9.06');self.assertEqual(r['priced'],2);self.assertEqual(r['unresolved'],2);self.assertFalse(r['complete']);self.assertFalse(r['physical_count_confirmed'])
    def test_report_changed_identity(self):
        b=self.report();self.lot['rows'][0]['color']='white'
        with self.assertRaises(ValueError):self.val([b])
    def test_raw_replay_tamper(self):
        x=json.loads(self.report());x['review']['weighted_mean_item_eur']='1000.00'
        with self.assertRaises(ValueError):self.val([u.encode(x)])
    def test_duplicates_block(self):self.assertEqual(self.val([self.report(),self.report()])['priced'],0)
    def test_missing_and_stale(self):
        self.assertEqual(self.val([])['priced'],0);self.assertEqual(self.val(asof='2026-12-20')['priced'],0)
    def test_different_variant_same_code(self):
        self.lot['rows'][1]['color']='white';self.assertEqual(self.val()['priced'],1)
    def test_no_de(self):self.assertEqual(self.val([self.report(raw=real_scope(filters=False))])['priced'],0)
    def test_forecast(self):
        c=Costs('25','0','0','10','0','.30','0','0');r=u.forecast(self.lot,[self.report()],DAY,True,c,90,'50','0');self.assertEqual(r['assumed_sold'],1);self.assertEqual(str(r['forecast']['gross_eur']),'4.53');self.assertEqual(r['unresolved'],2)
    def test_json_duplicate_keys(self):
        with self.assertRaises(ValueError):u.load(b'{"a":1,"a":2}')
    def test_ui_full_workflow_no_db(self):
        with tempfile.TemporaryDirectory() as t:
            d=Data(Path(t)/'db',Path(t)/'photos');ui=UI(d,'x')
            try:
                self.assertIn('Kolekcja jeszcze niekupiona',ui.page('/lot-preview').decode())
                b=u.encode(self.lot);fields={'lot':[b.decode()],'confirmed':['yes']}
                p,m,h=ui.action('lot-load',{},[b]);self.assertIn('r1_status',h)
                for i,r in enumerate(self.lot['rows'],1):
                    for k in (*u.FIELDS,'status','duplicate_of'):fields[f'r{i}_{k}']=[r[k]]
                p,m,h=ui.action('lot-queue',fields,[]);self.assertIn('Hot Wheels GRX22',h);self.assertIn('Zadania cenowe: 1',h)
                f=dict(fields,sku=[self.sku],research_text=[self.raw],row=['2','10']);p,m,h=ui.action('lot-research',f,[]);self.assertIn('Sprawdź',h);self.assertIn('Wykluczono',h)
                p,m,blob=ui.action('lot-report',f,[]);self.assertEqual(p,'download');self.assertEqual(json.loads(blob)['review']['weighted_mean_item_eur'],'4.53')
                f.update({k:[v] for k,v in dict(as_of=DAY,purchase='25',inbound='0',days='90',sell_percent='100',discount_percent='0',other='0',fee_percent='10',fee_fixed_per_order='0',packing_per_order='0.30',outbound_per_order='0',target_profit='0').items()});p,m,h=ui.action('lot-estimate',f,[blob]);self.assertIn('9.06',h);self.assertIn('Brak pełnej wartości',h)
                self.assertFalse(d.catalog.all());self.assertFalse(d.comps.all());self.assertFalse(d.stock.all())
            finally:d.close()
