import json,tempfile,unittest,sqlite3
from contextlib import closing
from decimal import Decimal
from pathlib import Path
from PIL import Image
from test_v71 import session,actual
from jarvis_hw import inventory_receipt_v71 as receipt,stock_verify_v72 as verify,item_review_v73 as review,sku_pricing_v74 as price,draft_batch_v75 as draft,sales_handoff_v76 as handoff
from jarvis_hw.workflow import digest
from jarvis_hw.transfer import encoded
from app.identify import FIELDS
from app.stock import Stock
from app.catalog import Catalog

class Fixture(unittest.TestCase):
 def setUp(self):
    self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name);self.inbox=self.root/'receipt';self.s=session(full=True);receipt.export(self.s,actual(self.s),self.inbox,confirmed=True);self.v=verify.verify(self.inbox)
    self.skus=[r['sku'] for r in self.v['stock']];self.d=dict(snapshot_sha256=self.v['snapshot_sha256'],as_of='2026-12-10',rows=[])
    c=Catalog(self.inbox/'stock.sqlite3')
    try:
     for i,sku in enumerate(self.skus):
      p=self.root/f'unit{i}.png';Image.new('RGB',(20,20),(i*100,20,50)).save(p);car=c.get(sku)
      self.d['rows'].append(dict(sku=sku,observations={k:getattr(car,k) for k in FIELDS},note_de='Ungeöffnet. Test <script>.',photos=[str(p)],reviewed=True))
    finally:c.close()
 def review(self,rows=1):return review.prepare(self.inbox,dict(self.d,rows=self.d['rows'][:rows]))
 def pricing(self,r,basis='observed_median',value='10'):
    return dict(review_sha256=digest(encoded(r)),as_of='2026-12-10',costs=dict(fee_percent='10',fee_fixed_per_order='0',packing_per_order='1',outbound_per_order='0',target_profit='2'),rows=[dict(sku=x['sku'],price_eur=value,basis=basis,note='Synthetic fixture',reviewed=True) for x in r['rows']])
 def batch(self,n=1):
    r=self.review(n);p=price.prepare(self.inbox,r,self.pricing(r));folder=self.root/'batch';d=draft.export(self.inbox,r,p,folder,confirmed=True);return r,p,folder,d
 def rehash(self,folder,n):
    path=folder/'manifest.json';m=json.loads(path.read_text());m[n]=digest((folder/n).read_bytes());path.write_text(json.dumps(m))

class V72(Fixture):
 def test_valid(self):
    self.assertEqual(len(self.v['stock']),2);self.assertEqual(sum(int(Decimal(x['cost_eur'])*100) for x in self.v['stock']),901);self.assertFalse(self.v['source_verified'])
 def test_changed_readback(self):
    p=self.inbox/'stock_readback.json';p.write_text('[]')
    with self.assertRaises(ValueError):verify.verify(self.inbox)
    self.rehash(self.inbox,p.name)
    with self.assertRaises(ValueError):verify.verify(self.inbox)
 def test_db_semantic_tamper(self):
    with closing(sqlite3.connect(self.inbox/'stock.sqlite3')) as c, c:c.execute('UPDATE units SET cost=cost+1')
    self.rehash(self.inbox,'stock.sqlite3')
    with self.assertRaises(ValueError):verify.verify(self.inbox)
 def test_unexpected_schema(self):
    with closing(sqlite3.connect(self.inbox/'stock.sqlite3')) as c, c:c.execute('CREATE TABLE unexpected(a)')
    self.rehash(self.inbox,'stock.sqlite3')
    with self.assertRaises(ValueError):verify.verify(self.inbox)
 def test_sidecar(self):
    (self.inbox/'stock.sqlite3-wal').touch()
    with self.assertRaises(ValueError):verify.verify(self.inbox)

class V73(Fixture):
 def test_partial(self):
    r=self.review();self.assertEqual(r['pending'],self.skus[1:]);self.assertEqual(review.validate(self.inbox,r),r);self.assertFalse(r['publish_permitted'])
 def test_condition_conflict(self):
    self.d['rows'][0]['observations']['car_condition']='used'
    with self.assertRaises(ValueError):self.review()
 def test_duplicate_photo(self):
    self.d['rows'][1]['photos']=self.d['rows'][0]['photos']
    with self.assertRaises(ValueError):self.review(2)
 def test_changed_photo(self):
    r=self.review();Image.new('RGB',(20,20),'white').save(self.d['rows'][0]['photos'][0])
    with self.assertRaises(ValueError):review.validate(self.inbox,r)
 def test_invalid_image(self):
    from PIL import UnidentifiedImageError
    Path(self.d['rows'][0]['photos'][0]).write_bytes(b'not an image')
    with self.assertRaises((ValueError,UnidentifiedImageError)):self.review()
 def test_explicit_and_date(self):
    self.d['rows'][0]['reviewed']=False
    with self.assertRaises(ValueError):self.review()
    self.d['rows'][0]['reviewed']=True;self.d['as_of']='2026-12-09'
    with self.assertRaises(ValueError):self.review()

class V74(Fixture):
 def test_actual_unit_cost(self):
    r=self.review(2);p=price.prepare(self.inbox,r,self.pricing(r));self.assertEqual([x['cost_eur'] for x in p['rows']],['4.51','4.50']);self.assertEqual([x['forecast_profit_eur'] for x in p['rows']],['3.49','3.50']);self.assertEqual(p['rows'][0]['market_samples'],3);self.assertFalse(p['publish_permitted'])
 def test_wrong_market_basis(self):
    r=self.review()
    with self.assertRaises(ValueError):price.prepare(self.inbox,r,self.pricing(r,value='12'))
 def test_expired_evidence(self):
    r=self.review();d=self.pricing(r);d['as_of']='2027-04-01'
    with self.assertRaises(ValueError):price.prepare(self.inbox,r,d)
 def test_manual_below_target(self):
    r=self.review();p=price.prepare(self.inbox,r,self.pricing(r,'manual_asking','2'));self.assertFalse(p['rows'][0]['target_met']);self.assertEqual(p['rows'][0]['forecast_profit_eur'],'-3.71')
 def test_manual_without_current_market(self):
    r=self.review();d=self.pricing(r,'manual_asking','10');d['as_of']='2027-04-01';p=price.prepare(self.inbox,r,d);self.assertIsNone(p['rows'][0]['observed_item_eur']);self.assertEqual(p['rows'][0]['market_samples'],0)
 def test_unreviewed(self):
    r=self.review();d=self.pricing(r);d['rows'][0]['sku']=self.skus[1]
    with self.assertRaises(ValueError):price.prepare(self.inbox,r,d)

class V75(Fixture):
 def test_real_v24_draft(self):
    r,p,f,d=self.batch();self.assertEqual(len(d['rows']),1);self.assertIn('Toyota Supra',d['rows'][0]['title']);self.assertEqual(d['stock'][0]['status'],'draft');self.assertEqual(d['stock'][1]['status'],'stock');self.assertEqual(verify.verify(self.inbox),self.v)
    c=Catalog(f/'stock.sqlite3')
    try:self.assertEqual(Stock(c).drafts(),d['rows'])
    finally:c.close()
    self.assertEqual(draft.verify_batch(self.inbox,f)[0],d)
 def test_consent_existing(self):
    r,p,f,d=self.batch()
    with self.assertRaises(FileExistsError):draft.export(self.inbox,r,p,f,confirmed=True)
    with self.assertRaises(ValueError):draft.export(self.inbox,r,p,self.root/'other')
 def test_db_tamper(self):
    r,p,f,d=self.batch()
    with closing(sqlite3.connect(f/'stock.sqlite3')) as c, c:c.execute("UPDATE units SET status='sold'")
    self.rehash(f,'stock.sqlite3')
    with self.assertRaises(ValueError):draft.verify_batch(self.inbox,f)
 def test_draft_tamper(self):
    r,p,f,d=self.batch();d['rows'][0]['title']='Fake';(f/'drafts.json').write_text(json.dumps(d));self.rehash(f,'drafts.json')
    with self.assertRaises(ValueError):draft.verify_batch(self.inbox,f)

class V76(Fixture):
 def test_end_to_end(self):
    r,p,f,d=self.batch(2);out=self.root/'handoff';x=handoff.export(self.inbox,f,out,confirmed=True);self.assertEqual(len(x['rows']),2);self.assertFalse(x['publish_permitted']);self.assertEqual(x['publication_state'],'NOT_PUBLISHED');self.assertEqual(x['pending'],[])
    page=(out/'review.html').read_text();self.assertNotIn('<script>',page);self.assertIn('&lt;script&gt;',page)
    for row in x['rows']:
     for ph in row['photos']:self.assertEqual(digest((out/ph['file']).read_bytes()),ph['sha256']);self.assertFalse(Path(ph['file']).is_absolute())
    for n,h in json.loads((out/'manifest.json').read_text()).items():self.assertEqual(digest((out/n).read_bytes()),h)
 def test_reject_modified_photo(self):
    r,p,f,d=self.batch();n=next(f.glob('photo_*')).name;(f/n).write_bytes(b'tamper');self.rehash(f,n)
    with self.assertRaises(ValueError):handoff.export(self.inbox,f,self.root/'handoff',confirmed=True)
 def test_no_consent_or_pending(self):
    r,p,f,d=self.batch();out=self.root/'handoff'
    with self.assertRaises(ValueError):handoff.export(self.inbox,f,out)
    self.assertFalse(out.exists());x=handoff.export(self.inbox,f,out,confirmed=True);self.assertEqual(x['pending'],self.skus[1:])
