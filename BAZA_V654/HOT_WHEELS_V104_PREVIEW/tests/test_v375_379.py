import copy,json,tempfile,unittest,subprocess,sys
from pathlib import Path
from jarvis_hw import review_desk_v379 as m, market_data_v364 as vault
from jarvis_hw.transfer import encoded
from jarvis_hw.workflow import digest
from test_v61 import row,csv_rows
import test_v340_344 as old
ROOT=Path(__file__).resolve().parents[1]
REPORT=json.loads((ROOT/'checkpoints/v370_374/replay.json').read_text())
ZIP=ROOT.parent/'PRZEKAZANIE_HW4_R3/TEST_KOLEKCJI/JARVIS_V304_TEST_KOLEKCJI_51.zip'
def small(q=1):
 return dict(schema=m.SCHEMA,report_sha256='b'*64,quantity=q,rows=[dict(id='a'*16+'-L0001',photo='a'*64,box=[.1,.1,.4,.2],preferred='Toyota Supra',candidates=['Toyota Supra'],options=[],blocks=[],crop='',context='')],physical_count_confirmed=False,variant_confirmed=False,pricing_approved=False)
def dec(d,**kw):
 rows=[dict(id=r['id'],status='pending',duplicate_of='',**{k:'' for k in m.FIELDS}) for r in d['rows']];rows[0].update(kw);return dict(schema='jarvis-review-decisions-v379',desk_sha256=digest(encoded(d)),manual_review=True,rows=rows)
CAR=dict(status='distinct',casting='Toyota Supra',series='HW Speed Graphics',year='2015',code='CFH90',variant='standard',color='red',package='sealed',condition='new',evidence='Synthetic fixture checked by operator')
class V375(unittest.TestCase):
 def test_actual(self):
  d=m.desk(REPORT,ZIP,51);self.assertEqual(len(d['rows']),11);self.assertEqual(len({r['photo'] for r in d['rows']}),2);self.assertFalse(d['physical_count_confirmed']);self.assertTrue(all(r['crop'] and r['context'] for r in d['rows']))
 def test_bad_hash(self):
  r=copy.deepcopy(REPORT);r['rows'][0]['source_sha256']='a'*64;self.assertRaises(ValueError,m.desk,r,ZIP,51)
 def test_duplicate_region(self):
  r=copy.deepcopy(REPORT);r['rows'][1]['crop_box']=r['rows'][0]['crop_box'];self.assertRaises(ValueError,m.desk,r,ZIP,51)
class V376(unittest.TestCase):
 def test_html(self):
  d=m.desk(REPORT,ZIP,51);p=m.render(d);self.assertEqual(p.count('<section data-id='),11);self.assertIn('data:image/jpeg;base64,',p);self.assertIn('Zapisz decyzje JSON',p);self.assertFalse(any('reference' in r or 'correct' in r for r in d['rows']))
 def test_cli_build(self):
  with tempfile.TemporaryDirectory() as t:
   p=Path(t);args=[sys.executable,'-B','-m','jarvis_hw.review_desk_v379','build',str(ROOT/'checkpoints/v370_374/replay.json'),str(ZIP),'--quantity','51','--out',str(p/'desk.json'),'--html',str(p/'desk.html')];r=subprocess.run(args,capture_output=True);self.assertEqual(r.returncode,0,r.stderr);self.assertIn('<datalist', (p/'desk.html').read_text());self.assertNotEqual(subprocess.run(args,capture_output=True).returncode,0)
 def test_escape(self):
  d=small();d['rows'][0]['candidates']=['<script>bad</script>'];p=m.render(d);self.assertIn('&lt;script&gt;bad',p);self.assertNotIn('<script>bad',p)
class V377(unittest.TestCase):
 def test_pending(self):
  d=small();l=m.apply(d,dec(d));self.assertEqual(len(m.sold.validate_lot(l)),0);self.assertEqual(l['rows'][0]['status'],'pending')
 def test_correction(self):
  d=small();x=dec(d,**dict(CAR,casting='Honda Civic'));l=m.apply(d,x);self.assertEqual(l['rows'][0]['casting'],'Honda Civic');self.assertEqual(len(m.sold.validate_lot(l)),1)
 def test_incomplete(self):
  d=small();self.assertRaises(ValueError,m.apply,d,dec(d,**dict(CAR,code='')))
 def test_changed_desk(self):
  d=small();x=dec(d,**CAR);d['quantity']=2;self.assertRaises(ValueError,m.apply,d,x)
 def test_no_consent(self):
  d=small();x=dec(d,**CAR);x['manual_review']=False;self.assertRaises(ValueError,m.apply,d,x)
 def test_duplicate(self):
  d=small(2);d['rows'].append(dict(d['rows'][0],id='a'*16+'-L0002',box=[.5,.1,.8,.2]));x=dec(d,**CAR);x['rows'][1].update(status='duplicate',duplicate_of=d['rows'][0]['id'],evidence='same physical object');l=m.apply(d,x);self.assertEqual(len(m.sold.validate_lot(l)),1)
class V378(unittest.TestCase):
 def test_vault(self):
  d=small(2);x=dec(d,**CAR);l=m.apply(d,x)
  with tempfile.TemporaryDirectory() as t:
   db=Path(t)/'db';vault.initialize(db,mode='simulation');vault.ingest(db,l,csv_rows([row(i) for i in (1,2,3)]),'2026-12-10',mode='simulation',reviewed=True);r=m.valuation(d,x,db,'2026-12-10',mode='simulation');self.assertEqual(r['coverage']['priced'],1);self.assertEqual(r['coverage']['unpriced'],1);self.assertFalse(r['pricing_approved'])
 def test_no_data(self):
  d=small();x=dec(d,**CAR)
  with tempfile.TemporaryDirectory() as t:
   db=Path(t)/'db';vault.initialize(db,mode='simulation');r=m.valuation(d,x,db,'2026-12-10',mode='simulation');self.assertEqual(r['coverage']['priced'],0)
class V379(old.Base):
 def run_new(self,confirmed=True):
  e=self.entries[self.ids[0]];d=small();x=dec(d,**CAR);return m.panel(d,x,self.raw,self.cap,self.now,'synthetic_fixture',e['review'],e['sales_csv'],True,old.s.P,old.c.P,old.s.C,old.POL,listing_confirmed=confirmed)
 def test_flow(self):
  r=self.run_new();self.assertEqual(r['meta']['summary']['single'],1);self.assertFalse(r['queue']['notifications_sent'])
 def test_binding_required(self):self.assertRaises(ValueError,self.run_new,False)
 def test_qty(self):
  e=self.entries[self.ids[0]];d=small(2);self.assertRaises(ValueError,m.panel,d,dec(d,**CAR),self.raw,self.cap,self.now,'synthetic_fixture',e['review'],e['sales_csv'],True,old.s.P,old.c.P,old.s.C,old.POL,listing_confirmed=True)
