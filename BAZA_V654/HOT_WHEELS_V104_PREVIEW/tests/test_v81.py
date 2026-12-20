import copy,json,sqlite3
from test_v76 import Fixture
from jarvis_hw import operations_v81 as ops
from jarvis_hw.workflow import digest
from jarvis_hw.transfer import encoded
from app.stock import cents

class OpsFixture(Fixture):
 def setUp(self):
    super().setUp();_,_,self.b,_=self.batch(2)
    self.ledger=dict(schema='jarvis-operations-v81',base_sha256=digest(encoded(json.loads((self.b/'manifest.json').read_text()))),as_of='2026-12-15',confirmed=True,events=[])
 def e(self,t,**kw):return dict(type=t,on='2026-12-10',confirmed=True,evidence='Synthetic document',**kw)
 def listed(self):
    for i,sku in enumerate(self.skus):self.ledger['events'].append(self.e('listing',sku=sku,url='https://www.ebay.de/itm/'+str(123456789000+i)))
 def ordered(self):
    self.listed();lines=[]
    for i,sku in enumerate(self.skus):lines.append(dict(line_id='L'+str(i),sku=sku,listing_id=str(123456789000+i),item_revenue='10',buyer_shipping='2',fees='1',shipping='1.50',packing='0.50',other='0'))
    totals={k:str(sum(cents(r[k]) for r in lines)/100) for k in ('item_revenue','buyer_shipping','fees','shipping','packing','other')}
    self.ledger['events'].append(self.e('order',order_id='O1',totals=totals,lines=lines))
 def sent(self):self.ordered();self.ledger['events'].append(self.e('shipment',package_id='P1',order_id='O1',lines=['L0','L1']))
 def adjust(self,refund='12',credit='1',other='0'):self.ledger['events'].append(self.e('adjustment',event_id='A1',line_id='L0',refund=refund,fee_credit=credit,other=other))
 def returned(self):self.ledger['events'].append(self.e('return',event_id='R1',line_id='L0',new_sku='RETURN1',possession_confirmed=True))
 def run_ledger(self):return ops.replay(self.inbox,self.b,self.ledger)
 def invalid(self):
    with self.assertRaises((ValueError,sqlite3.IntegrityError)):self.run_ledger()

class V77(OpsFixture):
 def test_listed(self):
    self.listed();r=self.run_ledger();self.assertEqual([x['status'] for x in r['inventory']],['listed','listed']);self.assertFalse(r['remote_actions']);self.assertEqual(r['listings'][0]['listing_id'],'123456789000')
 def test_missing_confirmation(self):self.listed();self.ledger['events'][0]['confirmed']=False;self.invalid()
 def test_wrong_url(self):self.listed();self.ledger['events'][0]['url']='https://example.org/itm/123456789000';self.invalid()
 def test_duplicate_listing(self):self.listed();self.ledger['events'][1]['url']=self.ledger['events'][0]['url'];self.invalid()
 def test_wrong_base(self):self.ledger['base_sha256']='0'*64;self.invalid()

class V78(OpsFixture):
 def test_two_items(self):
    self.ordered();r=self.run_ledger();self.assertEqual(r['recorded_profit_before_tax_eur'],'8.99');self.assertEqual(len(r['sales']),2);self.assertEqual(r['remaining_inventory_cost_eur'],'0.00');self.assertEqual(r['orders'][0]['totals']['shipping'],300)
 def test_bad_allocations(self):self.ordered();self.ledger['events'][-1]['totals']['fees']='3';self.invalid()
 def test_wrong_listing(self):self.ordered();self.ledger['events'][-1]['lines'][0]['listing_id']='123456789001';self.invalid()
 def test_duplicate_sku(self):self.ordered();self.ledger['events'][-1]['lines'][1]['sku']=self.skus[0];self.invalid()
 def test_duplicate_order(self):self.ordered();self.ledger['events'].append(copy.deepcopy(self.ledger['events'][-1]));self.invalid()
 def test_reject_future(self):self.ordered();self.ledger['events'][-1]['on']='2026-12-16';self.invalid()

class V79(OpsFixture):
 def test_grouped_shipment(self):
    self.sent();r=self.run_ledger();self.assertEqual([x['status'] for x in r['dispatch']],['sent','sent']);self.assertEqual(r['recorded_profit_before_tax_eur'],'8.99');self.assertEqual(len(r['packages']),1)
 def test_partial_shipment(self):
    self.sent();self.ledger['events'][-1]['lines']=['L0'];r=self.run_ledger();self.assertEqual([x['status'] for x in r['dispatch']],['sent','pending'])
 def test_double_dispatch(self):self.sent();e=copy.deepcopy(self.ledger['events'][-1]);e['package_id']='P2';self.ledger['events'].append(e);self.invalid()
 def test_cross_order(self):self.sent();self.ledger['events'][-1]['lines']=['L0','unknown'];self.invalid()
 def test_full_refund_hold(self):
    self.ordered();self.adjust();self.ledger['events'].append(self.e('shipment',package_id='P1',order_id='O1',lines=['L0']));self.invalid()

class V80(OpsFixture):
 def test_partial_refund(self):
    self.sent();self.adjust('3','0.50','1');r=self.run_ledger();self.assertEqual(r['recorded_profit_before_tax_eur'],'5.49');self.assertEqual(r['remaining_inventory_cost_eur'],'0.00');self.assertEqual(r['sales'][0]['refund_eur'],'3.00')
 def test_return_full(self):
    self.sent();self.adjust();self.returned();r=self.run_ledger();self.assertEqual(r['sales'][0]['cost_eur'],'0.00');self.assertEqual(r['sales'][0]['profit_eur'],'-2.00');self.assertEqual(r['remaining_inventory_cost_eur'],'4.51');self.assertEqual(r['recorded_profit_before_tax_eur'],'2.50');self.assertEqual(r['dispatch'][0]['status'],'returned');self.assertEqual([x['status'] for x in r['inventory'] if x['sku']=='RETURN1'],['stock'])
 def test_return_no_refund(self):self.sent();self.returned();self.invalid()
 def test_excess_refund(self):self.sent();self.adjust('12.01');self.invalid()
 def test_no_possession(self):self.sent();self.adjust();self.returned();self.ledger['events'][-1]['possession_confirmed']=False;self.invalid()
 def test_no_dispatch_return(self):self.ordered();self.adjust();self.returned();self.invalid()

class V81(OpsFixture):
 def test_export_replay(self):
    self.sent();self.adjust();self.returned();out=self.root/'ops';r=ops.export(self.inbox,self.b,self.ledger,out);self.assertEqual(ops.verify_export(self.inbox,self.b,out),(self.ledger,r));self.assertFalse(r['source_verified']);self.assertFalse(r['production_imported']);self.assertIn('2.50',(out/'report.html').read_text())
 def test_report_tamper(self):
    self.sent();out=self.root/'ops';r=ops.export(self.inbox,self.b,self.ledger,out);r['recorded_profit_before_tax_eur']='999';(out/'report.json').write_text(json.dumps(r));self.rehash(out,'report.json')
    with self.assertRaises(ValueError):ops.verify_export(self.inbox,self.b,out)
 def test_append_only(self):
    self.sent();out=self.root/'ops';ops.export(self.inbox,self.b,self.ledger,out);self.ledger['as_of']='2026-12-16';self.adjust();self.ledger['events'][-1]['on']='2026-12-16';r=ops.extend(self.inbox,self.b,out,self.ledger,self.root/'next');self.assertEqual(r['recorded_profit_before_tax_eur'],'-2.01')
 def test_no_rewrite(self):
    self.sent();out=self.root/'ops';ops.export(self.inbox,self.b,self.ledger,out);self.ledger['events'][0]['evidence']='Edited'
    with self.assertRaises(ValueError):ops.extend(self.inbox,self.b,out,self.ledger,self.root/'next')
 def test_failed_export_no_output(self):
    self.ordered();self.ledger['events'][-1]['totals']['shipping']='1';out=self.root/'ops'
    with self.assertRaises(ValueError):ops.export(self.inbox,self.b,self.ledger,out)
    self.assertFalse(out.exists())

 def test_html_tamper(self):
    self.sent();out=self.root/'ops';ops.export(self.inbox,self.b,self.ledger,out);(out/'report.html').write_text('<html>False result</html>');self.rehash(out,'report.html')
    with self.assertRaises(ValueError):ops.verify_export(self.inbox,self.b,out)
