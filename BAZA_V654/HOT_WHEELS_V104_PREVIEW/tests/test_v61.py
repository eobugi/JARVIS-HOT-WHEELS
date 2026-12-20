import copy,csv,io,json,unittest
from pathlib import Path
from test_series import CAT,scan,obs
from test_next_series import Fixture,LEGACY
from test_v46 import SCAN
from jarvis_hw import quality_v57 as q,review_bridge_v58 as bridge58,bridge,sold_evidence_v59 as sold,price_coverage_v60 as prices,purchase_scenarios_v61 as purchase

class V57(unittest.TestCase):
 def test_real_accounting(self):
    a=q.audit(SCAN);self.assertEqual(a['observations'],142);self.assertEqual(a['tiles'],5);self.assertEqual(len(a['text_regions']),28);self.assertEqual(sum(r['reads'] for r in a['text_regions'])+len(a['unassigned_ids']),142);self.assertFalse(a['physical_count_confirmed'])
 def test_empty(self):self.assertIsNone(q.audit(scan([]))['median_box_height_px'])
 def test_small(self):
    s=scan([obs('Honda Civic',(.1,.1,.4,.105))]);s['height']=1000;self.assertEqual(q.audit(s)['small_read_ids'],['O00001'])
 def test_invalid(self):
    s=scan([]);s['width']=0
    with self.assertRaises(ValueError):q.audit(s)

class V58(Fixture):
 def test_bridge_and_export(self):
    out=self.root/'new_report';p=bridge58.build(self.saved,CAT,out);self.assertEqual(p,bridge.prepare(self.saved,out));r=json.loads((out/'report.json').read_text());self.assertEqual(r['mode'],'v46_label_lines');d=self.root/'d.json';d.write_text(json.dumps({**{k:p[k] for k in ('source_sha256','scan_sha256','report_sha256','review_sha256','manual_sha256')},'decisions':[dict(id=p['rows'][0]['legacy_id'],decision='correct',name='Porsche 911 Carrera RS 2.7',note='Synthetic review')]}));result=bridge.export_review(self.saved,out,d,self.root/'reviewed',LEGACY,consent=True);self.assertEqual(result['updated_name_reviews'],1);self.assertFalse(result['pricing_approved']);self.assertIn(';pending;', (self.saved/'review.csv').read_text())
 def test_existing(self):
    with self.assertRaises(FileExistsError):bridge58.build(self.saved,CAT,self.saved)
 def test_nested(self):
    with self.assertRaises(ValueError):bridge58.build(self.saved,CAT,self.saved/'nested')
 def test_tamper(self):
    out=self.root/'r';bridge58.build(self.saved,CAT,out);(out/'report.json').write_text('{}')
    with self.assertRaises(ValueError):bridge.prepare(self.saved,out)

def lot():
    h='a'*64
    r=dict(id=h[:16]+'-L0001',photo=h,box=[.1,.1,.4,.2],reviewed_name='Toyota Supra',name_decision='manual',name_note='fixture',status='distinct',duplicate_of='',casting='Toyota Supra',series='HW Speed Graphics',year='2015',code='CFH90',variant='standard',color='red',package='sealed',condition='new',evidence='Synthetic test only')
    r2=dict(r,id=h[:16]+'-L0002',box=[.5,.1,.8,.2]);return dict(schema='jarvis-photo-lot-v18',declared_quantity=3,source_evidence=[dict(photo=h,scan_sha256=h,review_sha256=h,manual_sha256=h,native_ocr=False)],rows=[r,r2])
def row(i=1,**kw):
    x=dict(sku='a'*16+'-L0001',url='https://www.ebay.de/itm/'+str(123456780000+i),title='Hot Wheels Toyota Supra CFH90 red',sold_date='2026-12-01',item_eur='10.00',shipping_eur='2.00',evidence='authorized_export',review_note='Synthetic fixture, not a real sale');x.update(kw);return x
def csv_rows(rows):
    f=io.StringIO();w=csv.DictWriter(f,fieldnames=sold.HEADER,delimiter=';');w.writeheader();w.writerows(rows);return f.getvalue()
DAY='2026-12-10'
def packet(l,rows):return sold.prepare(l,csv_rows(rows),DAY,reviewed=True)
class V59(unittest.TestCase):
 def test_review_required(self):
    with self.assertRaises(ValueError):sold.prepare(lot(),csv_rows([row()]),DAY)
 def test_bound_and_tamper(self):
    l=lot();p=packet(l,[row()]);self.assertEqual(len(sold.verify(l,p)),1);self.assertFalse(p['source_verified']);p['rows'][0]['item_eur']='99.00'
    with self.assertRaises(ValueError):sold.verify(l,p)
 def test_changed_lot(self):
    l=lot();p=packet(l,[row()]);l['declared_quantity']=4
    with self.assertRaises(ValueError):sold.verify(l,p)
 def test_duplicate(self):
    with self.assertRaises(ValueError):packet(lot(),[row(),row(sku='a'*16+'-L0002')])
 def test_bad_evidence(self):
    for kw in (dict(evidence='manual_listing'),dict(item_eur=''),dict(shipping_eur=''),dict(sold_date='2026-12-11'),dict(title='Hot Wheels Toyota Supra CFJ41 Super Treasure Hunt'),dict(title='Hot Wheels Toyota Supra CFH90 Konvolut')):
     with self.subTest(kw=kw),self.assertRaises(ValueError):packet(lot(),[row(**kw)])

class V60(unittest.TestCase):
 def test_shared_samples(self):
    l=lot();r=prices.coverage(l,[packet(l,[row(1,item_eur='4.00'),row(2,item_eur='8.00'),row(3,item_eur='10.00')])],DAY);self.assertEqual((r['priced'],r['unpriced']),(2,1));self.assertEqual(r['rows'][0]['observed_item_eur'],dict(low='4.00',median='8.00',high='10.00'));self.assertEqual(r['rows'][1]['samples'],3)
 def test_insufficient(self):
    l=lot();r=prices.coverage(l,[packet(l,[row()])],DAY);self.assertEqual(r['priced'],0);self.assertIsNone(r['rows'][0]['observed_item_eur'])
 def test_repeat_cross_packets(self):
    l=lot();p=packet(l,[row()]);r=prices.coverage(l,[p,p],DAY);self.assertEqual(r['rows'][0]['samples'],0);self.assertEqual(len(r['excluded']),2)
 def test_old(self):
    l=lot();r=prices.coverage(l,[packet(l,[row(sold_date='2026-01-01')])],DAY);self.assertEqual(r['excluded'][0]['reason'],'outside_age_window')
 def test_no_prices(self):self.assertEqual(prices.coverage(lot(),[],DAY)['unpriced'],3)

COST=dict(purchase='5',inbound='1',other='0',fee_percent='10',fee_fixed_per_order='0',packing_per_order='1',outbound_per_order='0',target_profit='2')
S=dict(name='base',basis='median',sell_percent='100',discount_percent='0',days=30)
class V61(unittest.TestCase):
 def test_profit_and_partial(self):
    l=lot();p=packet(l,[row(1),row(2),row(3)]);r=purchase.plan(l,[p],DAY,COST,[S]);s=r['scenarios'][0];self.assertEqual(s['forecast']['profit_before_tax_eur'],'10.00');self.assertEqual(s['partial_scenario_ceiling_eur'],'13.00');self.assertEqual(s['unsold_or_unpriced'],1);self.assertFalse(r['full_purchase_approval'])
 def test_zero_prices(self):
    r=purchase.plan(lot(),[],DAY,COST,[S]);self.assertIsNone(r['scenarios'][0]['partial_scenario_ceiling_eur']);self.assertEqual(r['scenarios'][0]['forecast']['profit_before_tax_eur'],'-6.00')
 def test_discount_and_sell(self):
    l=lot();p=packet(l,[row(1),row(2),row(3)]);s=purchase.plan(l,[p],DAY,COST,[dict(S,sell_percent='50',discount_percent='20')])['scenarios'][0];self.assertEqual(s['assumed_sold'],1);self.assertEqual(s['forecast']['gross_eur'],'8.00')
 def test_invalid_percent(self):
    with self.assertRaises(ValueError):purchase.plan(lot(),[],DAY,COST,[dict(S,sell_percent='101')])
 def test_cli_no_overwrite(self):
    from subprocess import run
    import tempfile,sys
    with tempfile.TemporaryDirectory() as t:
        root=Path(t);l=root/'lot.json';l.write_text(json.dumps(lot()));out=root/'coverage.json';args=[sys.executable,'-B','-m','jarvis_hw.purchase_scenarios_v61','coverage',str(l),'--as-of',DAY,'--out',str(out)]
        r=run(args,capture_output=True);self.assertEqual(r.returncode,0,r.stderr);self.assertEqual(json.loads(out.read_text())['unpriced'],3);old=out.read_bytes();self.assertNotEqual(run(args,capture_output=True).returncode,0);self.assertEqual(out.read_bytes(),old)
