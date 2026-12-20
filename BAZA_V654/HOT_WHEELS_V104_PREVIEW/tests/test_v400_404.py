import copy,io,json,subprocess,sys,tempfile,unittest,zipfile
from pathlib import Path
from PIL import Image,ImageDraw
from jarvis_hw import apple_panel_v404 as m, review_desk_v379 as manual
from jarvis_hw.transfer import encoded
from jarvis_hw.workflow import digest
from test_v375_379 import dec,CAR
from test_v395_399 import RAW,FROZEN,IMAGES,CAT
ROOT=Path(__file__).resolve().parents[2]
REFS=json.loads((ROOT/m.REF).read_text()); ZIP=ROOT/m.PHOTOS
class Base(unittest.TestCase):
 @classmethod
 def setUpClass(cls):cls.d=m.build(RAW,FROZEN,IMAGES,CAT,REFS,ZIP,51)
class V400(Base):
 def test_binding(self):
  d=self.d;self.assertEqual(len(d['rows']),11);self.assertEqual(len({r['photo'] for r in d['rows']}),2);self.assertEqual(set(d['apple_evidence']),{r['id'] for r in d['rows']});self.assertFalse(d['apple_meta']['remote_image_hash_verified'])
 def test_labels_not_used(self):
  f=copy.deepcopy(FROZEN);f.pop('manual');d=m.build(RAW,f,IMAGES,CAT,REFS,ZIP,51);self.assertEqual(self.d['rows'],d['rows']);self.assertEqual(self.d['apple_evidence'],d['apple_evidence'])
 def test_catalog_mismatch(self):
  self.assertRaises(ValueError,m.build,RAW,dict(FROZEN,catalog_sha256='0'*64),IMAGES,CAT,REFS,ZIP,51)
 def test_wrong_archive(self):
  with tempfile.TemporaryDirectory() as t:
   p=Path(t)/'z.zip'
   with zipfile.ZipFile(p,'w'):pass
   self.assertRaises(ValueError,m.build,RAW,FROZEN,IMAGES,CAT,REFS,p,51)
class V401(Base):
 def test_candidates(self):
  self.assertEqual(sum(bool(r['candidates']) for r in self.d['rows']),11);self.assertEqual(sum(bool(r['preferred']) for r in self.d['rows']),4)
 def test_scope_and_ranks(self):
  r=next(r for r in self.d['rows'] if 'Batmobile' in r['candidates']);self.assertIsNone(r['preferred']);self.assertIn('scope_unresolved',r['blocks']);self.assertFalse(self.d['apple_evidence'][r['id']]['confirmed'])
 def test_variant_clues(self):
  for r in self.d['rows']:
   self.assertTrue(all('conflicts' in o for o in r['options'])); self.assertNotIn('reference',r)
  self.assertFalse(self.d['variant_confirmed']);self.assertFalse(self.d['pricing_approved'])
class V402(Base):
 def test_html(self):
  h=m.render(self.d);self.assertEqual(h.count('<section data-id='),11);self.assertEqual(h.count('Preferowana sugestia do sprawdzenia:'),11);self.assertEqual(h.count('threshold tylko audyt'),11);self.assertIn('JARVIS V404',h);self.assertIn('Zapisz decyzje JSON',h);self.assertIn(digest(encoded(self.d)),h);self.assertNotIn('name="casting" value=',h)
 def test_escape(self):
  d=copy.deepcopy(self.d);v=next(iter(d['apple_evidence'].values()));v['reads']['gray']['lines']=[dict(text='<script>INJECT</script>',confidence=1)];h=m.render(d);self.assertIn('&lt;script&gt;INJECT',h);self.assertNotIn('<script>INJECT',h)
 def test_pending(self):
  l=manual.apply(self.d,dec(self.d));self.assertEqual(len(manual.sold.validate_lot(l)),0)
 def test_incomplete(self):self.assertRaises(ValueError,manual.apply,self.d,dec(self.d,status='distinct',casting='Batmobile'))
 def test_desk_binding(self):
  d=copy.deepcopy(self.d);x=dec(d);d['apple_meta']['remote_image_hash_verified']=True;self.assertRaises(ValueError,manual.apply,d,x)
class V403(unittest.TestCase):
 @classmethod
 def setUpClass(cls):cls.p=m.freeze(ROOT);cls.h=digest(encoded(cls.p))
 def test_freeze(self):
  f=self.p['freeze'];self.assertIn(m.CAT,f['files']);self.assertIn(m.APP+'/jarvis_hw/apple_panel_v404.py',f['files']);self.assertEqual(len(f['fingerprints']),10);self.assertFalse(self.p['independent_holdout_executed'])
 def test_known(self):
  with zipfile.ZipFile(ZIP) as z:blob=z.read(next(n for n in z.namelist() if n.startswith('originals/')))
  with tempfile.TemporaryDirectory() as t:
   p=Path(t)/'known.webp';p.write_bytes(blob);self.assertRaisesRegex(ValueError,'Known development',m.intake,ROOT,self.p,self.h,p,{})
 def test_near(self):
  with zipfile.ZipFile(ZIP) as z:blob=z.read(next(n for n in z.namelist() if n.startswith('originals/')))
  with tempfile.TemporaryDirectory() as t:
   p=Path(t)/'near.png';Image.open(io.BytesIO(blob)).save(p);self.assertRaisesRegex(ValueError,'Possible reused',m.intake,ROOT,self.p,self.h,p,{})
 def test_packet_tamper(self):self.assertRaisesRegex(ValueError,'Protocol hash',m.intake,ROOT,self.p,'0'*64,'unused',{})
 def test_synthetic_intake(self):
  with tempfile.TemporaryDirectory() as t:
   p=Path(t)/'fresh.png';im=Image.new('RGB',(480,320),'white');dr=ImageDraw.Draw(im);dr.rectangle((30,30,190,170),fill='black');dr.ellipse((250,80,440,280),fill='black');im.save(p)
   ref=dict(schema='jarvis-label-reference-v48',source_sha256=digest(p.read_bytes()),width=480,height=320,kind='independent_unverified',region_kind='label_reference',reviewer_note='Synthetic gate test only',complete_review=True,regions=[dict(id='R0001',box=[.1,.1,.4,.5],expected='Example')]);r=m.intake(ROOT,self.p,self.h,p,ref);self.assertFalse(r['receipt']['independence_verified']);self.assertFalse(r['ocr_executed'])
class V404(unittest.TestCase):
 def test_cli_build(self):
  with tempfile.TemporaryDirectory() as t:
   p=Path(t);args=[sys.executable,'-B','-m','jarvis_hw.apple_panel_v404','build',str(ROOT/'RAPORTY_M1/V394/apple_vision_44.json'),str(IMAGES/'report.json'),str(IMAGES),str(CAT),str(ROOT/m.REF),str(ZIP),'--quantity','51','--out',str(p/'desk.json'),'--html',str(p/'review.html')];r=subprocess.run(args,capture_output=True);self.assertEqual(r.returncode,0,r.stderr);self.assertEqual(json.loads(r.stdout)['confirmed'],0);self.assertTrue((p/'review.html').is_file());self.assertNotEqual(subprocess.run(args,capture_output=True).returncode,0)
 def test_cli_freeze(self):
  with tempfile.TemporaryDirectory() as t:
   p=Path(t)/'freeze.json';r=subprocess.run([sys.executable,'-B','-m','jarvis_hw.apple_panel_v404','freeze',str(ROOT),'--out',str(p)],capture_output=True);self.assertEqual(r.returncode,0,r.stderr);self.assertEqual(r.stdout.decode().strip(),digest(encoded(json.loads(p.read_text()))))
