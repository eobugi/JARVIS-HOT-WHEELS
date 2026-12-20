import copy,json,subprocess,sys,unittest,shutil
from pathlib import Path
from test_v410_414 import Base,ROOT
from jarvis_hw import apple_auto_review_v419 as m, apple_auto_v414 as auto

class Review(Base):
 def desk(self):
  p=self.pred();return m.build(*self.args(),self.raw,p,m.sha(p),self.photo)
 def build(self,p=None,ph=None):
  p=self.pred() if p is None else p;return m.build(*self.args(),self.raw,p,m.sha(p) if ph is None else ph,self.photo)
 def decisions(self,d):return dict(schema=m.DECISIONS,desk_sha256=m.sha(d),manual_review=True,rows=[dict(id=r['id'],status='pending',name='',note='') for r in d['rows']])

class V415(Review):
 def test_binding(self):
  d=self.desk();self.assertEqual(d['photo_sha256'],self.man['source_sha256']);self.assertEqual(len(d['rows']),2);self.assertTrue(all(r['status']=='pending' and r['preferred'] is None for r in d['rows']));self.assertFalse(d['physical_detection'])
 def test_wrong_photo(self):
  p=self.pred();self.photo.write_bytes(b'wrong');self.assertRaisesRegex(ValueError,'Photo hash',self.build,p)
 def test_tampered_prediction(self):
  p=self.pred();p['rows'][0]['confirmed']=True;self.assertRaisesRegex(ValueError,'Prediction replay',self.build,p)
 def test_wrong_anchor(self):self.assertRaisesRegex(ValueError,'Prediction replay',self.build,None,'0'*64)
 def test_derivation(self):
  # Internally consistent but different tile bytes, same dimensions and mode.
  from PIL import Image
  r=self.man['reads'][0];path=self.out/(r['id']+'.png');Image.new('L',tuple(r['size']),5).save(path);r['image_sha256']=m.digest(path.read_bytes());(self.out/'input.json').write_bytes(m.encoded(self.man));self.mh=m.sha(self.man);self.assertRaisesRegex(ValueError,'Image derivation',self.build)

class V416(Review):
 def test_overlay(self):
  d=self.desk();h=m.render(d,m.sha(d));self.assertIn('left:30.000000%;top:30.000000%',h);self.assertIn('href="#A0001"',h);self.assertIn('id="A0001"',h);self.assertEqual(h.count('class="mark '),2)
 def test_unknown(self):
  self.add('full',[.1,.1,.2,.2],'3+');d=self.desk();h=m.render(d,m.sha(d));self.assertIn('mark unknown',h);self.assertEqual(len(d['rows']),3);self.assertIn('Brak propozycji',h)
 def test_empty(self):
  for r in self.raw:r['lines']=[]
  d=self.desk();self.assertEqual(d['rows'],[]);self.assertIn('Nie oznacza braku samochodów',m.render(d,m.sha(d)))
 def test_padding(self):
  self.raw[0]['lines'].append(dict(text='PAD',confidence=1,box=[0,0,.005,.005]));d=self.desk();self.assertIn('padding_only',m.render(d,m.sha(d)))

class V417(Review):
 def test_conflict(self):
  self.raw[1]['lines'][0]['text']='BATMOBILE';d=self.desk();h=m.render(d,m.sha(d));self.assertIn('mark conflict',h);self.assertIn('data-candidate=',h);self.assertIn('data-filter="conflict"',h)
 def test_escape(self):
  self.add('full',[.1,.1,.2,.2],'<script>alert(1)</script>');d=self.desk();h=m.render(d,m.sha(d));self.assertNotIn('<script>alert(1)</script>',h);self.assertIn('&lt;script&gt;',h)
 def test_no_default(self):
  d=self.desk();h=m.render(d,m.sha(d));self.assertIn('<input name="name" maxlength="500">',h);self.assertNotIn('selected',h);self.assertIn('connect-src \'none\'',h);self.assertIn('manual_review:true',h)
 def test_script(self):
  if not shutil.which('node'):self.skipTest('Node unavailable')
  path=self.base/'script.js';path.write_text(m.SCRIPT);r=subprocess.run(['node','--check',str(path)],capture_output=True);self.assertEqual(r.returncode,0,r.stderr)

class V418(Review):
 def test_pending(self):
  d=self.desk();r=m.apply(d,m.sha(d),self.decisions(d));self.assertTrue(all(x['status']=='pending' for x in r['rows']));self.assertFalse(r['pricing_approved']);self.assertFalse(r['physical_count_confirmed'])
 def test_correction(self):
  d=self.desk();q=self.decisions(d);q['rows'][0].update(status='label',name='Manual correction',note='Checked label');r=m.apply(d,m.sha(d),q);self.assertEqual(r['rows'][0]['manual_name'],'Manual correction');self.assertFalse(r['rows'][0]['listed_candidate']);self.assertFalse(r['variant_confirmed'])
 def test_manual_candidate(self):
  d=self.desk();q=self.decisions(d);q['rows'][0].update(status='label',name=d['rows'][0]['candidates'][0]['name'],note='Checked label');self.assertTrue(m.apply(d,m.sha(d),q)['rows'][0]['listed_candidate'])
 def test_no_consent(self):
  d=self.desk();q=self.decisions(d);q['manual_review']=False;self.assertRaises(ValueError,m.apply,d,m.sha(d),q)
 def test_incomplete(self):
  d=self.desk();q=self.decisions(d);q['rows'][0].update(status='label',name='Batmobile');self.assertRaisesRegex(ValueError,'Incomplete',m.apply,d,m.sha(d),q)
 def test_duplicate_missing(self):
  d=self.desk();q=self.decisions(d);q['rows'][1]=q['rows'][0];self.assertRaises(ValueError,m.apply,d,m.sha(d),q);q['rows'].pop();self.assertRaisesRegex(ValueError,'Each region',m.apply,d,m.sha(d),q)
 def test_no_hidden_approval(self):
  d=self.desk();q=self.decisions(d);q['rows'][0].update(status='pending',name='Batmobile');self.assertRaises(ValueError,m.apply,d,m.sha(d),q);q['rows'][0].update(status='not_label',name='',note='');self.assertRaises(ValueError,m.apply,d,m.sha(d),q)
 def test_wrong_desk(self):
  d=self.desk();q=self.decisions(d);d['rows'][0]['crop']='changed';self.assertRaises(ValueError,m.apply,d,m.sha(d),q)

class V419(Review):
 def test_export_verify(self):
  d=self.desk();out=self.base/'desk';r=m.export(d,out);self.assertEqual(m.verify(out,r['desk_sha256']),d);self.assertRaises(FileExistsError,m.export,d,out)
 def test_modified_html(self):
  d=self.desk();out=self.base/'desk';r=m.export(d,out);(out/'review.html').write_text('changed');self.assertRaisesRegex(ValueError,'bundle mismatch',m.verify,out,r['desk_sha256'])
 def test_incomplete_bundle(self):
  d=self.desk();out=self.base/'desk';r=m.export(d,out);(out/'complete.json').unlink();self.assertRaises(ValueError,m.verify,out,r['desk_sha256'])
 def test_cli(self):
  p=self.base/'p.json';raw=self.base/'raw.json';pred=self.base/'pred.json';pr=self.pred();m.write_new(p,self.p);m.write_new(raw,self.raw);m.write_new(pred,pr);out=self.base/'desk'
  prefix=[sys.executable,'-B','-m','jarvis_hw.apple_auto_review_v419'];r=subprocess.run(prefix+['build',str(ROOT),str(p),self.h,str(self.photo),str(self.out),self.mh,str(raw),str(pred),m.sha(pr),'--out',str(out)],capture_output=True);self.assertEqual(r.returncode,0,r.stderr);h=r.stdout.decode().strip();d=m.verify(out,h);decision=self.base/'decision.json';m.write_new(decision,self.decisions(d));target=self.base/'reviewed.json';r=subprocess.run(prefix+['apply',str(out),h,str(decision),'--out',str(target)],capture_output=True);self.assertEqual(r.returncode,0,r.stderr);self.assertFalse(m.load(target)['pricing_approved'])
