import unittest,tempfile,sqlite3,json,csv,subprocess,sys
from pathlib import Path
from dataclasses import replace
from hashlib import sha256
from app.catalog import Catalog
from app.identify import review,approve,FIELDS
from app.drafts import make_draft
from app.stock import Stock
from app.bulk import export_review,export_template
from app.monitor import Monitor
from test_series import car,comp
class Base(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.p=Path(self.tmp.name)
        self.c=Catalog(self.p/'db');self.addCleanup(self.c.close)
        # Byte fixture tests evidence hashing only, not image decoding or vision.
        self.photo=self.p/'a.jpg';self.photo.write_bytes(b'photo fixture');self.a=car(photos=[str(self.photo)])
    def add(self): self.c.add_many([self.a]);return Stock(self.c)
    def receive(self):
        s=self.add();s.receive('L','test receipt','2026-12-01','3','1','0',['A']);return s
    def draft(self):
        s=self.receive();s.draft('A','10','manual synthetic','Testzustand',True);return s
    def listed(self):
        s=self.draft();s.record_listed('A','123','2026-12-02','RECORD_EXISTING_LISTING');return s
    def sold(self):
        s=self.listed();m=Monitor(s);m.sale('line','A','2026-12-03','test','10','2','1','2','0.50','0','RECORD_ACTUAL_SALE');return m
    def packet(self): return review(self.c,[str(self.photo)],{k:getattr(self.a,k) for k in FIELDS})
class Test06(Base):
    def test_candidate(self):
        self.c.add_many([self.a,replace(self.a,sku='B',variant='V2')]);p=review(self.c,[str(self.photo)],{'product_code':'test01'});self.assertEqual(len(p['candidates']),2);self.assertEqual(p['confidence'],'tentative')
    def test_variant(self):
        self.c.add_many([self.a]);self.assertEqual(review(self.c,[str(self.photo)],{'variant':'V2'})['confidence'],'unknown')
    def test_approval(self):
        approve(self.c,self.packet(),self.a,'operator','CONFIRM_MANUAL_REVIEW');self.assertEqual(self.c.get('A'),self.a);self.assertEqual(self.c.db.execute('SELECT COUNT(*) FROM identification').fetchone()[0],1)
    def test_missing(self):
        with self.assertRaises(ValueError): approve(self.c,review(self.c,[str(self.photo)],{}),self.a,'operator','CONFIRM_MANUAL_REVIEW')
    def test_changed_photo(self):
        p=self.packet();self.photo.write_bytes(b'changed');self.assertRaises(ValueError,approve,self.c,p,self.a,'operator','CONFIRM_MANUAL_REVIEW')
    def test_contradiction(self): self.assertRaises(ValueError,approve,self.c,self.packet(),replace(self.a,variant='V2'),'operator','CONFIRM_MANUAL_REVIEW')
    def test_no_confirmation(self): self.assertRaises(ValueError,approve,self.c,self.packet(),self.a,'operator','')
class Test07(Base):
    def test_german(self):
        d=make_draft(self.a,'5','manual','Test',True);self.assertIn('OVP',d['title']);self.assertIn('Originalverpackung',d['description']);self.assertFalse(d['publish_permitted']);self.assertEqual(d['marketplace'],'EBAY_DE')
    def test_title(self): self.assertRaises(ValueError,make_draft,replace(self.a,casting='x'*85),'5','manual','Test',True)
    def test_tentative(self): self.assertRaises(ValueError,make_draft,replace(self.a,confidence='tentative'),'5','manual','Test',True)
    def test_missing_picture(self): self.assertRaises(ValueError,make_draft,replace(self.a,photos=[]),'5','manual','Test',True)
    def test_unreviewed(self): self.assertRaises(ValueError,make_draft,self.a,'5','manual','Test',False)
    def test_unknown_condition(self): self.assertRaises(ValueError,make_draft,replace(self.a,car_condition='mystery'),'5','manual','Test',True)
    def test_price(self): self.assertRaises(ValueError,make_draft,self.a,'0','manual','Test',True)
class Test08(Base):
    def test_split_cents(self):
        self.c.add_many([self.a,replace(self.a,sku='B'),replace(self.a,sku='C')]);s=Stock(self.c);rows=s.receive('L','receipt','2026-12-01','10','0','0',['C','B','A']);self.assertEqual([x['cost_eur'] for x in rows],['3.34','3.33','3.33'])
    def test_duplicate_lot(self):
        s=self.receive();self.assertRaises(sqlite3.IntegrityError,s.receive,'L','receipt','2026-12-01','2','0','0',['A']);self.assertEqual(len(s.all()),1)
    def test_duplicate_unit_rollback(self):
        s=self.receive();self.assertRaises(sqlite3.IntegrityError,s.receive,'L2','receipt','2026-12-01','2','0','0',['A']);self.assertEqual(s.db.execute('SELECT COUNT(*) FROM purchases').fetchone()[0],1)
    def test_status(self): self.assertEqual(self.listed().get('A')['status'],'listed')
    def test_cannot_redraft_listed(self): self.assertRaises(ValueError,self.listed().draft,'A','10','test','Test',True)
    def test_bad_date(self): self.assertRaises(ValueError,self.draft().record_listed,'A','123','2026-11-30','RECORD_EXISTING_LISTING')
    def test_missing_unit(self): self.assertRaises(ValueError,self.add().receive,'L','receipt','2026-12-01','1','0','0',['B'])
class Test09(Base):
    def template(self):
        p=self.p/'template.csv';p.write_text('SKU,Title,Description,Price,Quantity,Action\n');return p,{'confirmation':'REVIEWED_EBAY_DRAFT_TEMPLATE','sha256':sha256(p.read_bytes()).hexdigest(),'delimiter':',','header_index':0,'mapping':dict(sku='SKU',title='Title',description='Description',price_eur='Price',quantity='Quantity')}
    def test_bundle(self):
        s=self.draft();p=self.p/'out.json';self.assertEqual(export_review(s,['A'],p),1);self.assertFalse(json.loads(p.read_text())['publish_permitted'])
    def test_no_overwrite(self):
        s=self.draft();p=self.p/'out.json';p.write_text('safe');self.assertRaises(FileExistsError,export_review,s,['A'],p);self.assertEqual(p.read_text(),'safe')
    def test_template(self):
        s=self.draft();t,c=self.template();p=self.p/'out.csv';r=export_template(s,['A'],t,c,p);self.assertEqual(r['status'],'TEMPLATE_MAPPED_NOT_EBAY_VALIDATED');
        with p.open(encoding='utf-8-sig',newline='') as f: self.assertEqual(list(csv.DictReader(f))[0]['Action'],'')
    def test_template_changed(self):
        s=self.draft();t,c=self.template();t.write_text('changed');self.assertRaises(ValueError,export_template,s,['A'],t,c,self.p/'out.csv')
    def test_action_blocked(self):
        s=self.draft();t,c=self.template();c['constants']={'Action':'Add'};self.assertRaises(ValueError,export_template,s,['A'],t,c,self.p/'out.csv')
    def test_photo_changed(self):
        s=self.draft();self.photo.write_bytes(b'changed');self.assertRaises(ValueError,export_review,s,['A'],self.p/'out.json')
    def test_duplicate_selection(self): self.assertRaises(ValueError,export_review,self.draft(),['A','A'],self.p/'out.json')
class Test10(Base):
    def test_profit(self): self.assertEqual(self.sold().report('2026-12-07')['recorded_profit_before_tax_eur'],'4.50')
    def test_refund(self):
        m=self.sold();m.adjustment('R','line','2026-12-04','test','2','0.50','0.10');self.assertEqual(m.report('2026-12-07')['recorded_profit_before_tax_eur'],'2.90');self.assertEqual(m.report('2026-12-03')['recorded_profit_before_tax_eur'],'4.50')
    def test_refund_limit(self): self.assertRaises(ValueError,self.sold().adjustment,'R','line','2026-12-04','test','13','0','0')
    def test_duplicate_sale(self): self.assertRaises(ValueError,self.sold().sale,'line2','A','2026-12-03','test','10','2','1','2','0.50','0','RECORD_ACTUAL_SALE')
    def test_unsold(self): self.assertEqual(Monitor(self.listed()).report('2026-12-07')['currently_listed'][0]['days_listed'],5)
    def test_no_market_data(self): self.assertEqual(Monitor(self.listed()).report('2026-12-07')['currently_listed'][0]['sold_comparisons']['count'],0)
    def test_stock_not_sale(self): self.assertRaises(ValueError,Monitor(self.receive()).sale,'line','A','2026-12-03','test','10','2','1','2','0.50','0','RECORD_ACTUAL_SALE')
    def test_cli(self):
        r=subprocess.run([sys.executable,'-m','app.cli','--db',str(self.p/'db'),'monitor','--as-of','2026-12-07'],capture_output=True,text=True);self.assertEqual(r.returncode,0,r.stderr);self.assertEqual(json.loads(r.stdout)['recorded_profit_before_tax_eur'],'0.00')

    def test_own_price_observations(self):
        m=Monitor(self.listed());m.observe_listing('o1','A','2026-12-03','test','9','2');m.observe_listing('o2','A','2026-12-04','test','8','2')
        self.assertEqual(m.report('2026-12-03')['currently_listed'][0]['last_observed_own_price']['item_price_eur'],'9.00')
        self.assertEqual(m.report('2026-12-07')['currently_listed'][0]['last_observed_own_price']['item_price_eur'],'8.00')
    def test_own_price_unknown(self): self.assertIsNone(Monitor(self.listed()).report('2026-12-07')['currently_listed'][0]['last_observed_own_price'])
    def test_duplicate_observation(self):
        m=Monitor(self.listed());m.observe_listing('o1','A','2026-12-03','test','9','2');self.assertRaises(sqlite3.IntegrityError,m.observe_listing,'o2','A','2026-12-03','test','8','2')
