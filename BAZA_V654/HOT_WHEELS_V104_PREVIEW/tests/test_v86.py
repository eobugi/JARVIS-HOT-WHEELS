import copy,json,sqlite3
from PIL import Image
from test_v81 import OpsFixture
from jarvis_hw import operations_v86 as ops,operations_v81 as old
from jarvis_hw.workflow import digest

class Fixture86(OpsFixture):
 def setUp(self):
    super().setUp();self.ledger['schema']='jarvis-operations-v86'
 def run_ledger(self):return ops.replay(self.inbox,self.b,self.ledger)
 def cancel(self):self.ledger['events'].append(self.e('cancellation',event_id='C1',line_id='L0',new_sku='CANCEL1',possession_confirmed=True,cancellation_confirmed=True))
 def cancelled(self):self.ordered();self.adjust();self.cancel()
 def review_return(self,sku='CANCEL1'):
    p=self.root/'fresh.png';Image.new('RGB',(22,20),'green').save(p)
    self.ledger['events'].append(self.e('relist_review',event_id='RV1',sku=sku,observations=copy.deepcopy(self.d['rows'][0]['observations']),photos=[dict(path=str(p),sha256=digest(p.read_bytes()))],note_de='Verpackung erneut geprüft.',price_eur='11',price_source='Synthetic asking price',possession_confirmed=True))
 def location(self,sku=None):self.ledger['events'].append(self.e('storage',event_id='S1',skus=[sku or self.skus[0]],location='A 01'))

class V82(Fixture86):
 def test_cancel_full(self):
    self.cancelled();r=self.run_ledger();self.assertEqual(r['dispatch'][0]['status'],'cancelled');self.assertEqual(r['recorded_profit_before_tax_eur'],'2.50');self.assertEqual(r['remaining_inventory_cost_eur'],'4.51');self.assertEqual(r['inventory'][0]['status'],'stock')
 def test_cancel_after_shipment(self):self.sent();self.adjust();self.cancel();self.invalid()
 def test_no_full_refund(self):self.ordered();self.adjust('11');self.cancel();self.invalid()
 def test_no_possession(self):self.cancelled();self.ledger['events'][-1]['possession_confirmed']=False;self.invalid()
 def test_no_cancellation_confirmation(self):self.cancelled();self.ledger['events'][-1]['cancellation_confirmed']=False;self.invalid()
 def test_cancel_twice(self):self.cancelled();e=copy.deepcopy(self.ledger['events'][-1]);e.update(event_id='C2',new_sku='CANCEL2');self.ledger['events'].append(e);self.invalid()
 def test_cancel_cannot_dispatch(self):self.cancelled();self.ledger['events'].append(self.e('shipment',package_id='P2',order_id='O1',lines=['L0']));self.invalid()

class V83(Fixture86):
 def test_new_review_and_listing(self):
    self.cancelled();self.review_return();self.ledger['events'].append(self.e('listing',sku='CANCEL1',url='https://www.ebay.de/itm/123456789100'));r=self.run_ledger();self.assertEqual(r['relist_reviews'][0]['draft']['price_eur'],'11.00');self.assertFalse(r['relist_reviews'][0]['draft']['publish_permitted']);self.assertEqual(r['inventory'][0]['status'],'listed')
 def test_return_needs_review(self):self.cancelled();self.ledger['events'].append(self.e('listing',sku='CANCEL1',url='https://www.ebay.de/itm/123456789100'));self.invalid()
 def test_return_changed_condition(self):
    self.sent();self.adjust();self.returned();self.review_return('RETURN1');self.ledger['events'][-1]['observations']['package_condition']='damaged';r=self.run_ledger();self.assertIn('Verpackung beschädigt',r['relist_reviews'][0]['draft']['description'])
 def test_identity_conflict(self):self.cancelled();self.review_return();self.ledger['events'][-1]['observations']['product_code']='WRONG';self.invalid()
 def test_old_photo(self):
    self.cancelled();self.review_return();p=self.d['rows'][0]['photos'][0];self.ledger['events'][-1]['photos']=[dict(path=p,sha256=digest(__import__('pathlib').Path(p).read_bytes()))];self.invalid()
 def test_changed_photo(self):self.cancelled();self.review_return();Image.new('RGB',(22,20),'red').save(self.root/'fresh.png');self.invalid()
 def test_resale_no_double_cost(self):
    self.cancelled();self.review_return();self.ledger['events'].append(self.e('listing',sku='CANCEL1',url='https://www.ebay.de/itm/123456789100'));line=dict(line_id='L2',sku='CANCEL1',listing_id='123456789100',item_revenue='11',buyer_shipping='0',fees='0',shipping='0',packing='0',other='0');self.ledger['events'].append(self.e('order',order_id='O2',totals={k:line[k] for k in ('item_revenue','buyer_shipping','fees','shipping','packing','other')},lines=[line]));r=self.run_ledger();self.assertEqual(r['recorded_profit_before_tax_eur'],'8.99');self.assertEqual(r['remaining_inventory_cost_eur'],'0.00')

class V84(Fixture86):
 def test_location_and_pick_queue(self):
    self.location();self.ordered();r=self.run_ledger();self.assertEqual(r['storage']['pick_queue'][0]['location'],'A 01');self.assertEqual(r['storage']['unlocated_pending'],1);self.assertEqual(self.run_ledger(),r)
 def test_cannot_move_sold(self):self.ordered();self.location();self.invalid()
 def test_new_unit_location(self):self.cancelled();self.location('CANCEL1');self.assertEqual(self.run_ledger()['storage']['active'][0]['location'],'A 01')
 def test_invalid_location(self):self.location();self.ledger['events'][-1]['location']='<script>';self.invalid()
 def test_duplicate_event_id(self):self.cancelled();self.location('CANCEL1');self.ledger['events'][-1]['event_id']='C1';self.invalid()

class V85(Fixture86):
 def test_monthly_split(self):
    self.sent();self.adjust();self.returned();self.ledger['as_of']='2027-01-03';self.ledger['events'][-2]['on']='2027-01-01';self.ledger['events'][-1]['on']='2027-01-02';r=self.run_ledger();months={x['month']:x for x in r['monthly']};self.assertEqual(months['2026-12']['result_eur'],'8.99');self.assertEqual(months['2027-01']['result_eur'],'-6.49');self.assertTrue(months['2027-01']['partial_month']);self.assertEqual(months['2026-12']['purchases_eur'],'9.01')
 def test_no_sales(self):r=self.run_ledger();self.assertEqual(r['monthly'][0]['result_eur'],'0.00');self.assertEqual(r['monthly'][0]['purchases_eur'],'9.01')
 def test_monthly_extra_cost(self):self.sent();self.adjust('0','0','2');self.assertEqual(self.run_ledger()['monthly'][0]['result_eur'],'6.99')
 def test_monthly_empty_month(self):self.ledger['as_of']='2027-02-01';r=self.run_ledger();self.assertEqual([x['month'] for x in r['monthly']],['2026-12','2027-01','2027-02']);self.assertFalse(r['monthly'][1]['partial_month'])

class V86(Fixture86):
 def test_panel_export(self):
    self.cancelled();self.review_return();self.location('CANCEL1');out=self.root/'ops';r=ops.export(self.inbox,self.b,self.ledger,out);self.assertEqual(ops.verify_export(self.inbox,self.b,out),(self.ledger,r));page=(out/'report.html').read_text();self.assertIn('Anulowania',page);self.assertIn('A 01',page);self.assertIn('CANCEL1',page);self.assertFalse(r['remote_actions'])
 def test_upgrade_v81(self):
    self.ordered();self.ledger['schema']='jarvis-operations-v81';out=self.root/'old';old.export(self.inbox,self.b,self.ledger,out);self.ledger['schema']='jarvis-operations-v86';self.ledger['as_of']='2026-12-16';self.adjust();self.cancel();self.ledger['events'][-2]['on']=self.ledger['events'][-1]['on']='2026-12-16';r=ops.extend(self.inbox,self.b,out,self.ledger,self.root/'new');self.assertEqual(r['dispatch'][0]['status'],'cancelled')
 def test_no_rewrite(self):
    self.cancelled();out=self.root/'ops';ops.export(self.inbox,self.b,self.ledger,out);self.ledger['events'][0]['evidence']='Edited'
    with self.assertRaises(ValueError):ops.extend(self.inbox,self.b,out,self.ledger,self.root/'new')
 def test_report_tamper(self):
    self.cancelled();out=self.root/'ops';r=ops.export(self.inbox,self.b,self.ledger,out);r['monthly'][0]['result_eur']='99';(out/'report.json').write_text(json.dumps(r));self.rehash(out,'report.json')
    with self.assertRaises(ValueError):ops.verify_export(self.inbox,self.b,out)
 def test_legacy_schema_no_new_events(self):self.cancelled();self.ledger['schema']='jarvis-operations-v81';self.invalid()
 def test_html_escaped(self):
    self.cancelled();r=self.run_ledger();r['storage']['active'][0]['name']='<script>alert(1)</script>';page=ops.render(r);self.assertNotIn('<script>',page);self.assertIn('&lt;script&gt;',page)

 def test_no_downgrade(self):
    out=self.root/'ops';ops.export(self.inbox,self.b,self.ledger,out);self.ledger['schema']='jarvis-operations-v81'
    with self.assertRaises(ValueError):ops.extend(self.inbox,self.b,out,self.ledger,self.root/'new')
 def test_html_orders_shipments(self):
    self.sent();r=self.run_ledger();page=ops.render(r);self.assertIn('Zamówienia',page);self.assertIn('P1',page);self.assertIn('123456789000',page)
