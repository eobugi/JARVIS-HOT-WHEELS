import copy,json,subprocess,sys,tempfile,unittest,shutil
from pathlib import Path
from jarvis_hw import apple_review_session_v429 as m, apple_photo_flow_v424 as flow, apple_auto_review_v419 as review, apple_auto_v414 as auto
from test_v420_424 import Flow,ROOT

class Draft(unittest.TestCase):
 @classmethod
 def setUpClass(cls):cls.d=review.load(ROOT/'HOT_WHEELS_V104_PREVIEW/checkpoints/v415_419/demo_desk.json');cls.h=m.sha(cls.d)
 def setUp(self):self.s=m.initial(self.d,self.h)
 def check(self):return m.validate_draft(self.d,self.h,self.s)
 def final(self,**kw):
  p=dict(schema=m.FINAL,desk_sha256=self.h,draft=self.s,manual_review=True,whole_photo_reviewed=False);p.update(kw);return m.finalize(self.d,self.h,p)
 def fill(self):
  for r in self.s['rows']:r.update(status='not_label',note='Synthetic review')
 def missing(self):return dict(box=[.01,.01,.05,.05],name='Synthetic text',note='Read manually')

class V425(Draft):
 def test_initial(self):self.assertEqual(self.check(),self.s);self.assertTrue(all(r['status']=='pending' for r in self.s['rows']));self.assertNotIn('manual_review',self.s)
 def test_incomplete_allowed(self):self.s['rows'][0].update(status='label',name='Draft');self.s['missed']=[dict(box=[.1,.1,.2,.2],name='',note='')];self.assertEqual(self.check(),self.s)
 def test_wrong_hash(self):self.s['desk_sha256']='0'*64;self.assertRaises(ValueError,self.check)
 def test_duplicate(self):self.s['rows'][1]=self.s['rows'][0];self.assertRaises(ValueError,self.check)
 def test_missing_region(self):self.s['rows'].pop();self.assertRaises(ValueError,self.check)
 def test_injected_confirmation(self):self.s['manual_review']=True;self.assertRaises(ValueError,self.check)
 def test_bad_geometry(self):self.s['missed']=[dict(box=[0,0,1.1,1],name='',note='')];self.assertRaises(ValueError,self.check)
 def test_limit(self):self.s['missed']=[self.missing()]*151;self.assertRaises(ValueError,self.check)
 def test_long_text(self):self.s['whole_note']='x'*501;self.assertRaises(ValueError,self.check)

class V426(Draft):
 def test_final(self):self.fill();self.s['missed']=[self.missing()];r=self.final();self.assertEqual(len(r['audit']['manually_found']),1);self.assertFalse(r['pricing_approved']);self.assertFalse(r['physical_count_confirmed'])
 def test_no_consent(self):self.assertRaises(ValueError,self.final,manual_review=False)
 def test_incomplete(self):self.s['rows'][0].update(status='label',name='Draft');self.assertRaisesRegex(ValueError,'Incomplete',self.final)
 def test_whole_pending(self):self.s['whole_note']='Entire photo';self.assertRaisesRegex(ValueError,'no pending',self.final,whole_photo_reviewed=True)
 def test_whole_complete(self):self.fill();self.s['whole_note']='Entire photo';r=self.final(whole_photo_reviewed=True);self.assertTrue(r['audit']['whole_photo_review_attested']);self.assertFalse(r['independence_verified'])
 def test_missed_duplicate(self):self.s['missed']=[self.missing()]*2;self.assertRaisesRegex(ValueError,'Duplicate',self.final)
 def test_missed_existing(self):self.s['rows'][0].update(status='label',name='X',note='Read');self.s['missed']=[dict(box=self.d['rows'][0]['box'],name='X',note='Read')];self.assertRaisesRegex(ValueError,'Already reviewed',self.final)
 def test_missed_unfinished(self):self.s['missed']=[dict(box=[.1,.1,.2,.2],name='',note='')];self.assertRaises(ValueError,self.final)

class V427(Draft):
 def test_html(self):
  h=m.render(self.d,self.h)
  for x in ('id="pick"','id="add-miss"','id="save-draft"','id="load-draft"','id="whole"','id="confirm"','connect-src \'none\''):self.assertIn(x,h)
  self.assertNotIn(review.SCRIPT,h)
 def test_js(self):
  if not shutil.which('node'):self.skipTest('Node unavailable')
  with tempfile.TemporaryDirectory() as t:
   p=Path(t)/'check.js';p.write_text(m.render(self.d,self.h).split('<script>')[-1].split('</script>')[0]);q=subprocess.run(['node','--check',str(p)],capture_output=True,timeout=10);self.assertEqual(q.returncode,0,q.stderr)
 def test_hash(self):self.assertRaises(ValueError,m.render,self.d,'0'*64)

class V428(Flow):
 def ref(self):return dict(schema='jarvis-label-reference-v48',source_sha256=self.pr['photo_sha256'] if hasattr(self,'pr') else flow.digest(self.photo.read_bytes()),width=480,height=320,kind='independent_unverified',region_kind='label_reference',reviewer_note='Synthetic fixture, not independent evidence',complete_review=True,regions=[dict(id='R0001',box=[.3,.3,.5,.4],expected='Batmobile')])
 def test_reference_page(self):self.prepare();s=m.reference_page(ROOT,self.prep,self.ph);self.assertIn('jarvis-label-reference-v48',s);self.assertNotIn('BATMOBILE',s);self.assertNotIn('data-candidate',s)
 def test_reference_seal(self):self.prepare();ref=self.ref();r=m.seal_reference(ROOT,self.prep,self.ph,ref);self.assertEqual(r['reference_sha256'],m.sha(ref));self.assertFalse(r['independence_verified'])
 def test_reference_wrong_photo(self):self.prepare();ref=self.ref();ref['source_sha256']='0'*64;self.assertRaises(ValueError,m.seal_reference,ROOT,self.prep,self.ph,ref)
 def test_reference_not_complete(self):self.prepare();ref=self.ref();ref['complete_review']=False;self.assertRaises(ValueError,m.seal_reference,ROOT,self.prep,self.ph,ref)
 def test_score(self):
  self.prepare();ref=self.ref();seal=m.seal_reference(ROOT,self.prep,self.ph,ref);self.raw();rr=flow.finish(ROOT,self.prep,self.ph,self.out,raw_path=self.raw_path);r=m.evaluate(ROOT,self.prep,self.ph,self.out,m.sha(rr),ref,seal,m.sha(seal));self.assertEqual(r['score']['metrics']['spatial_matches'],1);self.assertEqual(r['score']['metrics']['candidate_found'],1);self.assertFalse(r['reference_order_attested']);self.assertEqual(r['mode'],'imported_unverified')
  ref['regions'][0]['expected']='Other';self.assertRaisesRegex(ValueError,'seal',m.evaluate,ROOT,self.prep,self.ph,self.out,m.sha(rr),ref,seal,m.sha(seal))

class V429(Flow):
 def test_cli(self):
  self.finish();rr,d=self.verify();h=rr['desk_sha256'];s=m.initial(d,h);draft=self.base/'draft.json';flow.write_new(draft,s);packet=self.base/'final.json';flow.write_new(packet,dict(schema=m.FINAL,desk_sha256=h,draft=s,manual_review=True,whole_photo_reviewed=False))
  prefix=[sys.executable,'-B','-m','jarvis_hw.apple_review_session_v429'];args=list(map(str,[ROOT,self.prep,self.ph,self.out,self.rh]))
  def call(cmd,*more):return subprocess.run(prefix+[cmd]+args+list(map(str,more)),capture_output=True,timeout=60)
  p=self.base/'panel.html';q=call('panel','--out',p);self.assertEqual(q.returncode,0,q.stderr);self.assertIn('JARVIS V429',p.read_text());self.assertNotEqual(call('panel','--out',p).returncode,0)
  q=call('draft-check',draft);self.assertEqual(q.returncode,0,q.stderr);self.assertTrue(json.loads(q.stdout)['draft_valid'])
  out=self.base/'audit.json';q=call('finalize',packet,'--out',out);self.assertEqual(q.returncode,0,q.stderr);self.assertEqual(flow.local_json(out)['audit']['pending'],1)
  self.assertNotEqual(call('finalize',packet,'--out',self.out/'audit.json').returncode,0)
 def test_duplicate_json_keys(self):self.assertRaisesRegex(ValueError,'Duplicate JSON key',flow.parse_json,'{"schema":"a","schema":"b"}')

if __name__=='__main__':unittest.main()
