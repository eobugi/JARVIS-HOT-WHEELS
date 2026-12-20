import copy, json, os, subprocess, sys, tempfile, unittest, zipfile
from pathlib import Path
from unittest.mock import patch
from PIL import Image,ImageDraw
from jarvis_hw import apple_holdout_v409 as m, apple_panel_v404 as panel
ROOT=Path(__file__).resolve().parents[2]

class Base(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
  cls.p=m.freeze(ROOT);cls.h=m.sha(cls.p)
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.base=Path(self.tmp.name)
  self.photo=self.base/'new.png';im=Image.new('RGB',(480,320),'white');dr=ImageDraw.Draw(im);dr.rectangle((30,30,190,170),fill='black');dr.ellipse((250,80,440,280),fill='black');im.save(self.photo)
  self.ref=dict(schema='jarvis-label-reference-v48',source_sha256=m.digest(self.photo.read_bytes()),width=480,height=320,kind='independent_unverified',region_kind='label_reference',reviewer_note='Synthetic fixture, not an independent collection',complete_review=True,regions=[dict(id='R0001',box=[.1,.1,.4,.5],expected="'70 Ford Escort RS1600"),dict(id='R0002',box=[.5,.2,.9,.8],expected=None)])
  self.out=self.base/'inputs';self.man=m.prepare(ROOT,self.p,self.h,self.photo,self.ref,self.out);self.mh=m.sha(self.man)
  self.raw=[dict(file=r['id']+'.png',lines=[dict(text='70 FORD ESCORT RS1600',confidence=1)] if r['id'].startswith('crop01') else []) for r in self.man['reads']]
 def args(self):return (ROOT,self.p,self.h,self.out,self.man,self.mh)
 def prediction(self):return m.predict(*self.args(),self.raw)
 def score(self,pred=None,ref=None):
  pred=self.prediction() if pred is None else pred
  return m.evaluate(*self.args(),self.raw,pred,m.sha(pred),self.photo,self.ref if ref is None else ref)

class V405(Base):
 def test_geometry(self):
  self.assertEqual(self.man['regions'][0]['box'],[48,32,192,160]);self.assertEqual(len(self.man['reads']),12);self.assertEqual(sum(r['profile']=='tile' for r in self.man['reads']),4);self.assertFalse(self.man['automatic_label_detection'])
 def test_profiles(self):
  self.assertEqual(len({r['image_sha256'] for r in self.man['reads'] if r['id'].startswith('crop01')}),4)
 def test_no_labels(self):
  self.assertNotIn('Ford',json.dumps(self.man));self.assertNotIn('expected',json.dumps(self.man));self.assertEqual(len(list(self.out.iterdir())),13)
 def test_no_overwrite(self):self.assertRaises(FileExistsError,m.prepare,ROOT,self.p,self.h,self.photo,self.ref,self.out)
 def test_known(self):
  with zipfile.ZipFile(ROOT/panel.PHOTOS) as z:self.photo.write_bytes(z.read(next(n for n in z.namelist() if n.startswith('originals/'))))
  self.assertRaisesRegex(ValueError,'Known development',m.prepare,ROOT,self.p,self.h,self.photo,self.ref,self.base/'bad')

class V406(Base):
 def test_verify(self):self.assertEqual(m.verify_input(*self.args()),ROOT)
 def test_tampered_image(self):
  (self.out/'crop01_gray.png').write_bytes(b'changed');self.assertRaisesRegex(ValueError,'Image hash',m.verify_input,*self.args())
 def test_missing_image(self):
  (self.out/'tile01.png').unlink();self.assertRaisesRegex(ValueError,'Unexpected bundle',m.verify_input,*self.args())
 def test_extra_file(self):
  (self.out/'extra.txt').write_text('extra');self.assertRaises(ValueError,m.verify_input,*self.args())
 def test_manifest_hash(self):self.assertRaisesRegex(ValueError,'Input manifest',m.verify_input,*self.args()[:-1],'0'*64)
 def test_protocol(self):
  p=copy.deepcopy(self.p);p['freeze']['files'][panel.APP+'/jarvis_hw/apple_holdout_v409.py']='0'*64;p['freeze_sha256']=m.sha(p['freeze']);self.assertRaisesRegex(ValueError,'Frozen input changed',m.verify_protocol,ROOT,p,m.sha(p))

class V407(Base):
 def test_import(self):
  g,t=m.import_batch(*self.args(),self.raw);self.assertEqual(set(g),{1,2});self.assertEqual(len(t),4);self.assertEqual(g[1]['gray']['expected_image_sha256'],self.man['reads'][0]['image_sha256'])
 def test_missing(self):self.assertRaises(ValueError,m.import_batch,*self.args(),self.raw[:-1])
 def test_duplicate(self):self.assertRaises(ValueError,m.import_batch,*self.args(),self.raw[:-1]+[self.raw[0]])
 def test_error(self):
  r=copy.deepcopy(self.raw);r[0]['error']='Vision could not read image';self.assertRaises(ValueError,m.import_batch,*self.args(),r)
 def test_nonfinite(self):
  r=copy.deepcopy(self.raw);r[0]['lines'][0]['confidence']=float('nan');self.assertRaises(ValueError,m.import_batch,*self.args(),r)
 def test_native_platform_guard(self):
  with patch.object(m.platform,'system',return_value='Linux'):self.assertRaisesRegex(RuntimeError,'macOS',m.native_read,*self.args())
 def test_native_mock(self):
  with patch.object(m.platform,'system',return_value='Darwin'),patch.object(m.platform,'machine',return_value='arm64'),patch.object(m.subprocess,'run',return_value=subprocess.CompletedProcess([],0,json.dumps(self.raw).encode(),b'')) as mock:
   self.assertEqual(m.native_read(*self.args()),self.raw);self.assertEqual(mock.call_args.args[0][0],'/usr/bin/swift');self.assertEqual(len(mock.call_args.args[0]),14)

class V408(Base):
 def test_score(self):
  pred=self.prediction();self.assertNotIn('expected',pred['rows'][0]);s=self.score(pred);self.assertEqual(s['metrics']['known'],1);self.assertEqual(s['metrics']['unknown'],1);self.assertEqual(s['metrics']['candidate_found'],1);self.assertEqual(s['metrics']['preferred_correct']+s['metrics']['preferred_wrong']+s['metrics']['abstained'],1);self.assertFalse(s['independence_verified']);self.assertFalse(s['automatic_detection_measured']);self.assertFalse(s['pricing_approved'])
 def test_reference_changed(self):
  r=copy.deepcopy(self.ref);r['regions'][0]['expected']='Batmobile';self.assertRaisesRegex(ValueError,'Reference changed',self.score,None,r)
 def test_prediction_changed(self):
  p=self.prediction();p['rows'][0]['preferred_review_name']='Batmobile';self.assertRaisesRegex(ValueError,'Prediction replay mismatch',self.score,p)
 def test_wrong_prediction_hash(self):
  p=self.prediction();self.assertRaisesRegex(ValueError,'Prediction hash',m.evaluate,*self.args(),self.raw,p,'0'*64,self.photo,self.ref)
 def test_year(self):self.assertFalse(m.equal_name('1970 Ford Escort RS1600','2070 Ford Escort RS1600'));self.assertTrue(m.equal_name("'70 Ford Escort RS1600",'1970 Ford Escort RS1600'))
 def test_tiles_not_ranked(self):
  p=self.prediction();r=copy.deepcopy(self.raw);r[-1]['lines']=[dict(text='BATMOBILE',confidence=1)];p2=m.predict(*self.args(),r);self.assertEqual(p['rows'],p2['rows']);self.assertNotEqual(p['tile_reads'],p2['tile_reads'])
 def test_unknown_preference(self):
  for r in self.raw:
   if r['file'].startswith('crop02'):r['lines']=[dict(text='70 FORD ESCORT RS1600',confidence=1)]
  s=self.score()['metrics'];self.assertEqual(s['unknown_with_preference'],1);self.assertEqual(s['known'],1)

class V409(Base):
 def test_cli(self):
  p=self.base/'p.json';raw=self.base/'raw.json';pred=self.base/'pred.json';m.write_new(p,self.p);m.write_new(raw,self.raw)
  cmd=[sys.executable,'-B','-m','jarvis_hw.apple_holdout_v409','predict',str(ROOT),str(p),self.h,str(self.out),self.mh,str(raw),'--out',str(pred)]
  r=subprocess.run(cmd,capture_output=True);self.assertEqual(r.returncode,0,r.stderr);self.assertEqual(r.stdout.decode().strip(),m.sha(m.load(pred)));self.assertNotEqual(subprocess.run(cmd,capture_output=True).returncode,0)
 def test_empty_reference(self):
  ref=dict(self.ref,regions=[]);out=self.base/'empty';man=m.prepare(ROOT,self.p,self.h,self.photo,ref,out);args=(ROOT,self.p,self.h,out,man,m.sha(man));raw=[dict(file=r['id']+'.png',lines=[]) for r in man['reads']];p=m.predict(*args,raw);s=m.evaluate(*args,raw,p,m.sha(p),self.photo,ref);self.assertEqual(s['metrics']['regions'],0);self.assertIsNone(s['metrics']['candidate_recall'])
