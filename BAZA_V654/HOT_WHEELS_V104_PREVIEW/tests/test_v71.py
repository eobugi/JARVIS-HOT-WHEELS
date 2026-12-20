import copy,json,tempfile,unittest,subprocess,sys
from pathlib import Path
from test_v61 import lot,row,packet,DAY,COST,S
from test_v66 import D,P
from jarvis_hw import lot_session_v67 as sess,collection_compare_v68 as comp,budget_plan_v69 as budget,seller_questions_v70 as seller,inventory_receipt_v71 as receipt
from jarvis_hw.workflow import digest
from jarvis_hw.transfer import encoded
from app.catalog import Catalog
from app.stock import Stock

def inputs(n=1,photo='a',full=False,priced=True):
 l=lot();h=photo*64
 for r in l['rows']:r['photo']=h;r['id']=h[:16]+r['id'][16:]
 l['source_evidence']=[dict(photo=h,scan_sha256=h,review_sha256=h,manual_sha256=h,native_ocr=False)]
 if full:l['declared_quantity']=2
 p=[packet(l,[row(j,sku=l['rows'][0]['id']) for j in (1,2,3)])] if priced else []
 return dict(offer=dict(lot_id='L'+str(n),title='Synthetic offer '+str(n),url='https://www.ebay.de/itm/'+str(987654321000+n),observed_on=DAY,purchase='5',inbound='0',quantity=l['declared_quantity'],items={}),lot=l,packets=p,as_of=DAY,costs=dict(COST,inbound='0'),scenarios=[S],options=[D,P],max_age=90,min_sales=3,seller_checks={k:False for k in sess.FLAGS},note='Synthetic fixture')
def session(*a,**kw):return sess.create(inputs(*a,**kw))
def selection(s):return dict(listing_id=s['listing_id'],transport=D['name'],scenario=S['name'])
def actual(s):return dict(session_sha256=digest(encoded(s)),purchased_on=DAY,received_on=DAY,as_of=DAY,actual_purchase_eur='7.01',actual_inbound_eur='2',actual_other_eur='0',receipt_note='Synthetic physical receipt',confirmed_skus=[r['id'] for r in s['inputs']['lot']['rows']],physical_count=2,physical_reviewed=True,purchase_confirmed=True)
class V67(unittest.TestCase):
 def test_replay(self):
  s=session();self.assertEqual(sess.validate(s),s);self.assertEqual(s['report']['gaps']['coverage']['priced'],2);self.assertFalse(s['purchase_approved'])
 def test_tamper(self):
  s=session();s['report']['blockers']=[]
  with self.assertRaises(ValueError):sess.validate(s)
 def test_changed_offer(self):
  for key,val in [('quantity',4),('purchase','6'),('inbound','1'),('observed_on','2026-12-11'),('items',{'existing':1})]:
   i=inputs();i['offer'][key]=val
   with self.subTest(key=key),self.assertRaises(ValueError):sess.create(i)
 def test_legacy_delivery_quote_not_double_counted(self):
  i=inputs();i['offer']['inbound']='8';r=sess.create(i)['report'];self.assertEqual(r['results'][0]['scenarios'][0]['forecast']['profit_before_tax_eur'],'3.00')
 def test_self_comparable(self):
  i=inputs();i['offer']['url']=row()['url']
  with self.assertRaises(ValueError):sess.create(i)
class V68(unittest.TestCase):
 def test_shared_comparable(self):
  a,b=session(),session(2,'b');r=comp.compare([a,b]);self.assertEqual(r['unique_comparable_ids'],3);self.assertEqual(len(r['shared_comparables']),3);self.assertFalse(r['shared_photos'])
 def test_duplicate_offer(self):
  a=session()
  with self.assertRaises(ValueError):comp.compare([a,a])
 def test_duplicate_photos(self):self.assertEqual(len(comp.compare([session(),session(2)])['shared_photos']),1)
 def test_price_conflict(self):
  i=inputs(2,'b');i['packets']=[packet(i['lot'],[row(1,sku=i['lot']['rows'][0]['id'],item_eur='9')])];r=comp.compare([session(),sess.create(i)]);self.assertEqual(len(r['conflicting_sales']),1)
class V69(unittest.TestCase):
 def test_cash_and_profit(self):
  a,b=session(),session(2,'b');r=budget.plan([a,b],[selection(a),selection(b)],'40',[]);self.assertEqual(r['modeled_cash_required_eur'],'34.00');self.assertEqual(r['forecast_profit_eur'],'6.00');self.assertEqual(r['remaining_eur'],'6.00');self.assertTrue(r['within_modeled_budget']);self.assertFalse(r['purchase_approved'])
 def test_reserved_and_shortfall(self):
  a,b=session(),session(2,'b');r=budget.plan([a,b],[selection(a)],'20',[dict(url=b['canonical_url'],amount_eur='5')]);self.assertEqual(r['remaining_eur'],'-2.00');self.assertFalse(r['within_modeled_budget'])
  with self.assertRaises(ValueError):budget.plan([a,b],[selection(b)],'20',[dict(url=b['canonical_url'],amount_eur='5')])
 def test_shared_photo_block(self):
  a,b=session(),session(2)
  with self.assertRaises(ValueError):budget.plan([a,b],[selection(a),selection(b)],'100',[])
 def test_conflicting_sale_block(self):
  a=session();i=inputs(2,'b');i['packets']=[packet(i['lot'],[row(1,sku=i['lot']['rows'][0]['id'],item_eur='9')])];b=sess.create(i)
  with self.assertRaises(ValueError):budget.plan([a,b],[selection(a)],'100',[])
 def test_horizon(self):
  a=session();i=inputs(2,'b');i['scenarios']=[dict(S,days=S['days']+1)];b=sess.create(i)
  with self.assertRaises(ValueError):budget.plan([a,b],[selection(a),selection(b)],'100',[])
class V70(unittest.TestCase):
 def test_gaps(self):
  r=seller.draft(session(),ask_pickup=True);self.assertIn('Wie viele',r['message']);self.assertIn('Abholung',r['message']);self.assertIn('gesamte Sammlung',r['message']);self.assertFalse(r['sent'])
 def test_no_questions(self):
  i=inputs(full=True);i['seller_checks']={k:True for k in sess.FLAGS};r=seller.draft(sess.create(i));self.assertEqual(r['message'],'');self.assertFalse(r['needs_review'])
 def test_photos_unresolved(self):
  i=inputs();i['seller_checks']={k:True for k in sess.FLAGS};r=seller.draft(sess.create(i));self.assertIn('Fotos aller',r['message']);self.assertNotIn('Wie viele',r['message'])
class V71(unittest.TestCase):
 def test_real_legacy_stock_interface(self):
  s=session(full=True);a=actual(s)
  with tempfile.TemporaryDirectory() as t:
   out=Path(t)/'stock';r=receipt.export(s,a,out,confirmed=True);self.assertEqual([x['cost_eur'] for x in r['stock']],['4.51','4.50']);self.assertFalse(r['production_imported']);self.assertEqual(r['manifest']['stock.sqlite3'],digest((out/'stock.sqlite3').read_bytes()));cat=Catalog(out/'stock.sqlite3')
   try:self.assertEqual(Stock(cat).all(),r['stock'])
   finally:cat.close()
   with self.assertRaises(FileExistsError):receipt.export(s,a,out,confirmed=True)
 def test_unresolved(self):
  s=session();a=actual(s)
  with self.assertRaises(ValueError):receipt.prepare(s,a)
 def test_no_consent_or_wrong_hash(self):
  s=session(full=True);a=actual(s)
  with tempfile.TemporaryDirectory() as t:
   p=Path(t)/'stock'
   with self.assertRaises(ValueError):receipt.export(s,a,p)
   self.assertFalse(p.exists())
  with self.assertRaises(ValueError):receipt.prepare(s,dict(a,session_sha256='0'*64))
 def test_invalid_receipt(self):
  s=session(full=True);a=actual(s)
  for kw in (dict(physical_reviewed=False),dict(confirmed_skus=[]),dict(actual_purchase_eur='-1'),dict(received_on='2026-12-09')):
   with self.subTest(kw=kw),self.assertRaises(ValueError):receipt.prepare(s,dict(a,**kw))
 def test_cli(self):
  with tempfile.TemporaryDirectory() as t:
   root=Path(t);i=root/'i.json';i.write_text(json.dumps(inputs()));o=root/'session.json';args=[sys.executable,'-B','-m','jarvis_hw.business_v71','session',str(i),'--out',str(o)];p=subprocess.run(args,capture_output=True);self.assertEqual(p.returncode,0,p.stderr);self.assertEqual(json.loads(o.read_text()),session());self.assertNotEqual(subprocess.run(args,capture_output=True).returncode,0)
