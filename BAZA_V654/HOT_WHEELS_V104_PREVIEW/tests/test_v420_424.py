import copy,json,os,subprocess,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image,ImageDraw
from jarvis_hw import apple_photo_flow_v424 as m, apple_auto_v414 as auto, apple_auto_review_v419 as review
from test_v410_414 import ROOT,native_box

class Flow(unittest.TestCase):
 @classmethod
 def setUpClass(cls):cls.protocol=auto.freeze(ROOT)
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.base=Path(self.tmp.name)
  self.photo=self.base/'new.png';im=Image.new('RGB',(480,320),'white');dr=ImageDraw.Draw(im);dr.rectangle((30,30,190,170),fill='black');dr.ellipse((250,80,440,280),fill='black');im.save(self.photo)
  self.prep=self.base/'prepared';self.out=self.base/'result';self.raw_path=self.base/'raw_external.json'
 def prepare(self):
  with patch.object(auto,'freeze',return_value=self.protocol):self.pr=m.prepare(ROOT,self.photo,self.prep)
  self.ph=m.sha(self.pr);self.man=auto.load(self.prep/'input'/'input.json');return self.pr
 def raw(self,empty=False):
  raw=[dict(file=r['id']+'.png',lines=[]) for r in self.man['reads']]
  if not empty:raw[0]['lines']=[dict(text='BATMOBILE',confidence=1,box=native_box(self.man['reads'][0],[.3,.3,.5,.4],self.man['size']))]
  self.raw_path.write_text(json.dumps(raw));return raw
 def finish(self,empty=False):
  self.prepare();self.raw(empty);self.rr=m.finish(ROOT,self.prep,self.ph,self.out,raw_path=self.raw_path);self.rh=m.sha(self.rr);return self.rr
 def verify(self):return m.verify(ROOT,self.prep,self.ph,self.out,self.rh)
 def decisions(self,d,status='pending'):
  return dict(schema=review.DECISIONS,desk_sha256=m.sha(d),manual_review=True,rows=[dict(id=r['id'],status=status,name='Batmobile' if status=='label' else '',note='Checked' if status!='pending' else '') for r in d['rows']])
 def data(self):
  self.finish();rr,d=self.verify();h=rr['desk_sha256'];return d,h,self.decisions(d),m.template(d,h)

class V420(Flow):
 def test_prepare(self):
  r=self.prepare();self.assertEqual(m.verify_prepared(ROOT,self.prep,self.ph)[1],r);self.assertEqual((self.prep/'source.image').read_bytes(),self.photo.read_bytes());self.assertEqual(self.prep.stat().st_mode&0o777,0o700)
 def test_no_overwrite(self):
  self.prepare();self.assertRaises(FileExistsError,m.prepare,ROOT,self.photo,self.prep)
 def test_root_output(self):self.assertRaisesRegex(ValueError,'outside application',m.prepare,ROOT,self.photo,ROOT/'blocked424')
 def test_source_snapshot(self):
  self.prepare();self.photo.write_bytes(b'changed');self.raw();r=m.finish(ROOT,self.prep,self.ph,self.out,raw_path=self.raw_path);self.assertEqual(r['mode'],'imported_unverified')
 def test_tamper_source(self):
  self.prepare();(self.prep/'source.image').write_bytes(b'changed');self.assertRaisesRegex(ValueError,'source mismatch',m.verify_prepared,ROOT,self.prep,self.ph)
 def test_wrong_anchor(self):
  self.prepare();self.assertRaisesRegex(ValueError,'Receipt anchor',m.verify_prepared,ROOT,self.prep,'0'*64)

class V421(Flow):
 def test_import(self):
  r=self.finish();self.assertEqual(r['mode'],'imported_unverified');self.assertFalse(r['native_origin_attested']);self.assertTrue((self.out/'review'/'review.html').is_file())
 def test_native_mock(self):
  self.prepare();raw=self.raw()
  with patch.object(auto,'native_read',return_value=raw) as f:r=m.finish(ROOT,self.prep,self.ph,self.out)
  f.assert_called_once();self.assertEqual(r['mode'],'native_runner');self.assertFalse(r['native_origin_attested'])
 def test_native_failure(self):
  self.prepare()
  with patch.object(auto,'native_read',side_effect=RuntimeError('native failed')):self.assertRaisesRegex(RuntimeError,'native failed',m.finish,ROOT,self.prep,self.ph,self.out)
  self.assertFalse(self.out.exists())
 def test_invalid_raw(self):
  self.prepare();self.raw_path.write_text('[]');self.assertRaises(ValueError,m.finish,ROOT,self.prep,self.ph,self.out,raw_path=self.raw_path);self.assertFalse(self.out.exists())
 def test_empty(self):
  self.finish(True);_,d=self.verify();self.assertEqual(d['rows'],[]);self.assertFalse(d['physical_detection'])
 def test_duplicate_raw_keys(self):
  self.prepare();self.raw_path.write_text('[{"file":"full.png","file":"other.png","lines":[]}]');self.assertRaisesRegex(ValueError,'Duplicate JSON key',m.finish,ROOT,self.prep,self.ph,self.out,raw_path=self.raw_path)
 def test_no_nested_result(self):
  self.prepare();self.raw();self.assertRaisesRegex(ValueError,'outside prepared',m.finish,ROOT,self.prep,self.ph,self.prep/'result',raw_path=self.raw_path)

class V422(Flow):
 def test_replay(self):
  r=self.finish();rr,d=self.verify();self.assertEqual(r,rr);self.assertEqual(len(d['rows']),1);self.assertFalse(d['pricing_approved'])
 def test_tamper_raw(self):
  self.finish();(self.out/'raw.json').write_text('[]');self.assertRaisesRegex(ValueError,'OCR or prediction',self.verify)
 def test_tamper_panel(self):
  self.finish();(self.out/'review'/'review.html').write_text('changed');self.assertRaises(ValueError,self.verify)
 def test_incomplete(self):
  self.finish();(self.out/'result.json').unlink();self.assertRaises(ValueError,self.verify)
 def test_wrong_prepared_anchor(self):
  self.finish();self.ph='0'*64;self.assertRaises(ValueError,self.verify)
 def test_bad_permissions(self):
  self.finish();(self.out/'prediction.json').chmod(0o644);self.assertRaisesRegex(ValueError,'Private regular',self.verify)
 def test_no_extra_files(self):
  self.finish();(self.out/'extra').touch();self.assertRaisesRegex(ValueError,'Unexpected|unexpected',self.verify)

class V423(Flow):
 def test_template(self):
  d,h,q,s=self.data();self.assertFalse(s['whole_photo_reviewed']);self.assertEqual(s['missed'],[]);self.assertEqual(m.audit(d,h,q,s)['pending'],1)
 def test_missing_label(self):
  d,h,q,s=self.data();s['missed']=[dict(box=[.1,.1,.2,.2],name='Other model',note='Read on package')];r=m.audit(d,h,q,s);self.assertEqual(r['manually_found'][0]['source'],'manual_missed_text');self.assertFalse(r['physical_count_confirmed'])
 def test_whole_photo(self):
  d,h,q,s=self.data();q=self.decisions(d,'label');s.update(whole_photo_reviewed=True,note='Entire image inspected');r=m.audit(d,h,q,s);self.assertTrue(r['whole_photo_review_attested']);self.assertFalse(r['pricing_approved']);self.assertFalse(r['independence_verified'])
 def test_pending_blocks(self):
  d,h,q,s=self.data();s.update(whole_photo_reviewed=True,note='Checked');self.assertRaisesRegex(ValueError,'no pending',m.audit,d,h,q,s)
 def test_bad_box(self):
  d,h,q,s=self.data();s['missed']=[dict(box=[0,0,2,1],name='X',note='Checked')];self.assertRaises(ValueError,m.audit,d,h,q,s)
 def test_duplicate(self):
  d,h,q,s=self.data();x=dict(box=[.1,.1,.2,.2],name='X',note='Checked');s['missed']=[x,x];self.assertRaisesRegex(ValueError,'Duplicate',m.audit,d,h,q,s)
 def test_existing(self):
  d,h,q,s=self.data();q=self.decisions(d,'label');s['missed']=[dict(box=d['rows'][0]['box'],name='X',note='Checked')];self.assertRaisesRegex(ValueError,'Already reviewed',m.audit,d,h,q,s)
 def test_wrong_desk(self):
  d,h,q,s=self.data();s['desk_sha256']='0'*64;self.assertRaisesRegex(ValueError,'Supplement binding',m.audit,d,h,q,s)

class V424(Flow):
 def test_run_mock(self):
  # Native mocked, but actual preparation, prediction and panel generation.
  def fake(root,p,ph,folder,man,mh):return [dict(file=r['id']+'.png',lines=[]) for r in man['reads']]
  with patch.object(auto,'freeze',return_value=self.protocol),patch.object(auto,'native_read',side_effect=fake):r=m.run(ROOT,self.photo,self.base/'session')
  self.assertTrue(Path(r['panel']).is_file());rr,d=m.verify(ROOT,self.base/'session'/'prepared',r['prepared_sha256'],self.base/'session'/'result',r['result_sha256']);self.assertEqual(rr['desk_sha256'],r['desk_sha256'])
 def test_save_protected(self):
  self.finish();self.assertRaisesRegex(ValueError,'must not modify',m.save_external,ROOT,self.out/'audit.json',{},(self.out,))
 def test_cli(self):
  self.finish();args=[sys.executable,'-B','-m','jarvis_hw.apple_photo_flow_v424','verify',str(ROOT),str(self.prep),self.ph,str(self.out),self.rh];r=subprocess.run(args,capture_output=True,timeout=60);self.assertEqual(r.returncode,0,r.stderr);self.assertTrue(json.loads(r.stdout)['verified'])

 def test_cli_pipeline(self):
  prefix=[sys.executable,'-B','-m','jarvis_hw.apple_photo_flow_v424']
  def call(*args):
   r=subprocess.run(prefix+list(map(str,args)),capture_output=True,timeout=60);self.assertEqual(r.returncode,0,r.stderr);return json.loads(r.stdout)
  self.ph=call('prepare',ROOT,self.photo,'--out',self.prep)['prepared_sha256'];self.man=auto.load(self.prep/'input'/'input.json');self.raw();r=call('finish',ROOT,self.prep,self.ph,'--out',self.out,'--import-raw',self.raw_path);self.rh=r['result_sha256'];self.assertEqual(r['mode'],'imported_unverified');_,d=self.verify()
  args=[ROOT,self.prep,self.ph,self.out,self.rh];supp=self.base/'supp.json';decision=self.base/'decision.json';audit=self.base/'audit.json'
  call('template',*args,'--out',supp);decision.write_text(json.dumps(self.decisions(d)));call('audit',*args,decision,supp,'--out',audit);self.assertEqual(auto.load(audit)['pending'],1)

if __name__=='__main__':unittest.main()
