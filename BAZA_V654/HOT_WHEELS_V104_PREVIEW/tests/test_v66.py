import csv,io,unittest,copy,json,tempfile,subprocess,sys
from pathlib import Path
from test_v61 import lot,row,packet,DAY,COST,S
from jarvis_hw import sales_intake_v62 as intake,research_gaps_v63 as gaps,sales_desk_v64 as desk,transport_v65 as transport,purchase_report_v66 as report
from jarvis_hw.transfer import encoded
from jarvis_hw.workflow import digest

def text(*rows):
 f=io.StringIO();w=csv.DictWriter(f,fieldnames=intake.FIELDS,delimiter=';');w.writeheader();w.writerows(rows);return f.getvalue()
def st(*rows):return intake.stage(lot(),text(*rows),DAY)
def srow(i=1,**kw):return dict(row(i,**{k:v for k,v in kw.items() if k!='kind'}),kind=kw.get('kind','sold'))
def decision(p,*ids):return dict(stage_sha256=digest(encoded(p)),accepted=list(ids))
D=dict(name='Dostawa',mode='delivery',delivery_eur='8',roundtrip_km='0',eur_per_km='0',extras_eur='0',hours='0',eur_per_hour='0',note='Synthetic quote')
P=dict(name='Odbiór',mode='pickup',delivery_eur='0',roundtrip_km='20',eur_per_km='0.25',extras_eur='1',hours='1',eur_per_hour='10',note='Synthetic assumptions')
class V62(unittest.TestCase):
 def test_mixed(self):
  p=st(srow(),srow(2,kind='active'),srow(3,kind='sold_price_unknown',item_eur=''));self.assertEqual([bool(x['blockers']) for x in p['rows']],[False,True,True]);a=intake.accept(lot(),p,decision(p,'S0001'),human_reviewed=True);self.assertEqual(len(a['rows']),1);self.assertFalse(a['pricing_approved'])
 def test_dupes(self):
  p=st(srow(),srow(kind='active'));self.assertTrue(all('duplicate_listing' in x['blockers'] for x in p['rows']))
 def test_review_and_tamper(self):
  p=st(srow());d=decision(p,'S0001');
  with self.assertRaises(ValueError):intake.accept(lot(),p,d)
  p['rows'][0]['row']['item_eur']='90'
  with self.assertRaises(ValueError):intake.accept(lot(),p,d,human_reviewed=True)
 def test_blocked_accept(self):
  p=st(srow(title='Other model'))
  with self.assertRaises(ValueError):intake.accept(lot(),p,decision(p,'S0001'),human_reviewed=True)
 def test_invalid_inputs(self):
  p=st(srow(sku='missing'),srow(2,url='https://example.com/itm/123456789'),srow(3,sold_date='2026-12-11'));self.assertTrue(all(r['blockers'] for r in p['rows']))
class V63(unittest.TestCase):
 def test_grouped_gap(self):
  l=lot();r=gaps.gaps(l,[packet(l,[row()])],DAY);self.assertEqual(len(r['identity_tasks']),1);self.assertEqual(r['identity_tasks'][0]['quantity'],2);self.assertEqual(r['identity_tasks'][0]['missing_sales'],2);self.assertEqual(r['unidentified_quantity'],1)
 def test_duplicate_exclusion(self):
  l=lot();p=packet(l,[row()]);r=gaps.gaps(l,[p,p],DAY);self.assertEqual(r['identity_tasks'][0]['missing_sales'],3)
 def test_pending(self):
  l=lot();r=l['rows'][1];r.update(status='pending',code='',evidence='');g=gaps.gaps(l,[],DAY);self.assertIn('code',g['pending_regions'][0]['missing_fields']);self.assertEqual(g['unidentified_quantity'],2)
 def test_covered(self):
  l=lot();r=gaps.gaps(l,[packet(l,[row(1),row(2),row(3)])],DAY);self.assertEqual(r['identity_tasks'][0]['missing_sales'],0);self.assertFalse(r['pricing_approved'])
class V64(unittest.TestCase):
 def test_escape(self):
  p=st(srow(review_note='<script>alert(1)</script>'));h=desk.render(lot(),p);self.assertIn('&lt;script&gt;alert(1)&lt;/script&gt;',h);self.assertNotIn('<script>alert(1)</script>',h)
 def test_blocked_disabled(self):
  p=st(srow(),srow(2,kind='auction'));h=desk.render(lot(),p);self.assertIn('data-id="S0002" disabled',h);self.assertIn('connect-src',h);self.assertIn(digest(encoded(p)),h);self.assertIn('CFH90 | 2015 | HW Speed Graphics | standard | red | sealed | new',h)
 def test_changed_packet(self):
  p=st(srow());p['rows']=[]
  with self.assertRaises(ValueError):desk.render(lot(),p)
class V65(unittest.TestCase):
 def test_order(self):
  r=transport.compare([D,P]);self.assertEqual(r['cash_order'],['Odbiór','Dostawa']);self.assertEqual(r['economic_order'],['Dostawa','Odbiór']);self.assertEqual(r['options'][1]['economic_eur'],'16.00')
 def test_mixed_mode(self):
  with self.assertRaises(ValueError):transport.compare([dict(D,roundtrip_km='10')])
 def test_bad_values(self):
  for x in (dict(P,eur_per_km='-1'),dict(P,note=''),dict(P,hours='nan')):
   with self.assertRaises(ValueError):transport.compare([x])
 def test_duplicate_names(self):
  with self.assertRaises(ValueError):transport.compare([P,P])
class V66(unittest.TestCase):
 def test_report(self):
  l=lot();p=packet(l,[row(1),row(2),row(3)]);r=report.build(l,[p],DAY,dict(COST,inbound='0'),[S],[D,P]);self.assertEqual(r['results'][0]['scenarios'][0]['forecast']['profit_before_tax_eur'],'3.00');self.assertEqual(r['results'][1]['scenarios'][0]['economic_profit_after_time_eur'],'-5.00');self.assertIn('sold_evidence_missing',r['blockers']);self.assertFalse(r['full_purchase_approval']);self.assertIn('Warunkowy limit',report.page(r))
 def test_no_prices(self):
  r=report.build(lot(),[],DAY,dict(COST,inbound='0'),[S],[D]);self.assertIn('no_priced_units',r['blockers']);self.assertIsNone(r['results'][0]['scenarios'][0]['partial_scenario_ceiling_eur'])
 def test_inbound_double_count(self):
  with self.assertRaises(ValueError):report.build(lot(),[],DAY,COST,[S],[D])
 def test_cli_and_no_overwrite(self):
  with tempfile.TemporaryDirectory() as t:
   root=Path(t)
   for name,v in [('lot',lot()),('cost',dict(COST,inbound='0')),('scenarios',[S]),('options',[D,P])]: (root/(name+'.json')).write_text(json.dumps(v))
   o=root/'report';cmd=[sys.executable,'-B','-m','jarvis_hw.purchase_report_v66','report',str(root/'lot.json'),'--as-of',DAY,'--costs',str(root/'cost.json'),'--scenarios',str(root/'scenarios.json'),'--options',str(root/'options.json'),'--out',str(o)]
   p=subprocess.run(cmd,capture_output=True);self.assertEqual(p.returncode,0,p.stderr);m=json.loads((o/'manifest.json').read_text());self.assertEqual(m['report.html'],digest((o/'report.html').read_bytes()));self.assertNotEqual(subprocess.run(cmd,capture_output=True).returncode,0)
