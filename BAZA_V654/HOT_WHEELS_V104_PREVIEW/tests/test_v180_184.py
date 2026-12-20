import io,json,tempfile,unittest,copy,subprocess,sys
from pathlib import Path
from PIL import Image,ImageDraw
from jarvis_hw import label_quality_v180 as q,label_priority_v181 as p,label_enhance_v182 as b,transcription_v183 as t,photo_review_v184 as w
from jarvis_hw.evidence import FLAGS
from jarvis_hw.workflow import digest
from jarvis_hw.transfer import encoded
from jarvis_hw.rank import Catalog

class Sample(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
        im=Image.new('RGB',(240,120),'#777777');d=ImageDraw.Draw(im)
        for x in range(25,75,5):d.rectangle((x,25,x+2,37),fill='white')
        f=io.BytesIO();im.save(f,'PNG');self.blob=f.getvalue()
        self.report=dict(schema='jarvis-candidate-audit-v1',source_sha256=digest(self.blob),width=240,height=120,rows=[dict(id='L1',box=[.1,.2,.32,.32],status='no_candidate',candidates=[]),dict(id='L2',box=[.5,.6,.8,.7],status='weak_evidence',candidates=[{}]),dict(id='L3',box=[.5,.1,.8,.2],status='manual_review',candidates=[{}])],**FLAGS)
        self.folder=self.root/'bundle';self.cat=self.root/'cat.csv';self.cat.write_text('name,source,status,reason\nExample Racer,fixture,eligible,\nOther Racer,fixture,excluded,test\n')
    def tearDown(self):self.tmp.cleanup()
    def build(self):return b.build(self.blob,self.report,self.folder)
    def decision(self,bundle):return dict(schema='jarvis-human-transcription-v183',bundle_sha256=digest(encoded(bundle)),reviewer_note='synthetic only',rows=[dict(id=r['id'],state='readable' if i==0 else 'unreadable',text='Example Racer' if i==0 else None) for i,r in enumerate(bundle['plan']['selected'])])

class V180(Sample):
    def test_quality(self):
        r=q.audit(self.blob,self.report);self.assertEqual(len(r['rows']),3);self.assertGreater(r['rows'][0]['quality']['luminance_range'],100);self.assertIn('low_local_gradient',r['rows'][1]['quality']['flags']);self.assertFalse(r['recognition_measured'])
    def test_bad_photo(self):self.assertRaises(ValueError,q.audit,self.blob+b'x',self.report)
    def test_bad_dims(self):self.report['width']=241;self.assertRaises(ValueError,q.audit,self.blob,self.report)
    def test_bad_flags(self):self.report['variant_confirmed']=True;self.assertRaises(ValueError,q.audit,self.blob,self.report)
    def test_duplicate(self):self.report['rows'].append(self.report['rows'][0]);self.assertRaises(ValueError,q.audit,self.blob,self.report)
    def test_tiny(self):self.assertIn('small_source_region',q.measure(Image.new('RGB',(1,1)))['flags'])

class V181(Sample):
    def test_prioritize(self):r=p.plan(self.blob,self.report,1);self.assertEqual([x['id'] for x in r['selected']],['L1']);self.assertEqual({x['reason'] for x in r['skipped']},{'existing_review_candidate','budget'})
    def test_overlap(self):self.report['rows'][1]['box']=self.report['rows'][0]['box'];r=p.plan(self.blob,self.report);self.assertEqual(len(r['selected']),1);self.assertIn('overlapping_review_crop',{x['reason'] for x in r['skipped']})
    def test_clipping(self):self.report['rows'][0]['box']=[0,0,.1,.1];self.assertEqual(p.plan(self.blob,self.report)['selected'][0]['source_rect'][:2],[0,0])
    def test_limit(self):self.assertRaises(ValueError,p.plan,self.blob,self.report,0)
    def test_no_mutation(self):old=copy.deepcopy(self.report);p.plan(self.blob,self.report);self.assertEqual(self.report,old)

class V182(Sample):
    def test_build(self):r=self.build();self.assertEqual(len(r['files']),6);self.assertEqual(b.verify(self.blob,self.report,self.folder),r);self.assertFalse(r['native_ocr_executed'])
    def test_geometry(self):r=self.build();self.assertEqual(len({tuple(f['size']) for f in r['files'] if f['region']=='L1'}),1)
    def test_tampered(self):r=self.build();(self.folder/r['files'][0]['file']).write_bytes(b'x');self.assertRaises(ValueError,b.verify,self.blob,self.report,self.folder)
    def test_rehashed_pixels(self):
        r=self.build();f=r['files'][0];path=self.folder/f['file'];Image.new('RGB',tuple(f['size']),'red').save(path);f['sha256']=digest(path.read_bytes());(self.folder/'bundle.json').write_bytes(encoded(r));(self.folder/'MANIFEST.sha256').write_text(''.join(f"{digest(x.read_bytes())}  {x.name}\n" for x in sorted(self.folder.iterdir()) if x.name!='MANIFEST.sha256'));self.assertRaises(ValueError,b.verify,self.blob,self.report,self.folder)
    def test_extra(self):self.build();(self.folder/'extra').touch();self.assertRaises(ValueError,b.verify,self.blob,self.report,self.folder)
    def test_changed_report(self):self.build();self.report['rows'][0]['status']='weak_evidence';self.assertRaises(ValueError,b.verify,self.blob,self.report,self.folder)
    def test_no_overwrite(self):self.build();self.assertRaises(FileExistsError,self.build)

class V183(Sample):
    def test_exact(self):r=self.build();d=self.decision(r);o=t.review(self.blob,self.report,self.folder,d,Catalog(self.cat));self.assertEqual(o['rows'][0]['exact_catalog_options'],[{'name':'Example Racer','scope':'eligible'}]);self.assertFalse(o['automatic_promotion']);self.assertFalse(o['rows'][0]['confirmed'])
    def test_no_fuzzy(self):r=self.build();d=self.decision(r);d['rows'][0]['text']='Examp1e Racer';self.assertEqual(t.review(self.blob,self.report,self.folder,d,Catalog(self.cat))['rows'][0]['exact_catalog_options'],[])
    def test_confusable_not_exact(self):
        r=self.build();d=self.decision(r);d['rows'][0]['text']='Еxample Racer';self.assertEqual(t.review(self.blob,self.report,self.folder,d,Catalog(self.cat))['rows'][0]['exact_catalog_options'],[])
    def test_excluded(self):r=self.build();d=self.decision(r);d['rows'][0]['text']='Other Racer';self.assertEqual(t.review(self.blob,self.report,self.folder,d,Catalog(self.cat))['rows'][0]['exact_catalog_options'][0]['scope'],'excluded')
    def test_missing(self):r=self.build();d=self.decision(r);d['rows'].pop();self.assertRaises(ValueError,t.review,self.blob,self.report,self.folder,d,Catalog(self.cat))
    def test_bad_hash(self):r=self.build();d=self.decision(r);d['bundle_sha256']='0'*64;self.assertRaises(ValueError,t.review,self.blob,self.report,self.folder,d,Catalog(self.cat))
    def test_unreadable_text(self):r=self.build();d=self.decision(r);d['rows'][1]['text']='guess';self.assertRaises(ValueError,t.review,self.blob,self.report,self.folder,d,Catalog(self.cat))

class V184(Sample):
    def test_page(self):self.build();s=w.page(self.blob,self.report,self.folder);self.assertIn('connect-src \'none\'',s);self.assertIn('data:image/png;base64,',s);self.assertIn('Zapisz odczyty JSON',s);self.assertNotIn('Example Racer',s)
    def test_cli(self):
        photo=self.root/'p.png';photo.write_bytes(self.blob);r=self.root/'r.json';r.write_bytes(encoded(self.report));args=['--photo',str(photo),'--report',str(r),'--bundle',str(self.folder)];cmd=[sys.executable,'-m','jarvis_hw.photo_review_v184'];subprocess.run(cmd+['build']+args,check=True,capture_output=True);bundle=b.verify(self.blob,self.report,self.folder);decision=self.root/'d.json';decision.write_bytes(encoded(self.decision(bundle)));page=self.root/'review.html';subprocess.run(cmd+['page']+args+['--out',str(page)],check=True,capture_output=True);self.assertTrue(page.exists());out=self.root/'out.json';subprocess.run(cmd+['import']+args+['--decision',str(decision),'--catalog',str(self.cat),'--out',str(out)],check=True,capture_output=True);self.assertFalse(json.loads(out.read_bytes())['variant_confirmed'])
    def test_page_empty(self):
        for r in self.report['rows']:r['status']='manual_review'
        self.build();self.assertIn('"ids": []',w.page(self.blob,self.report,self.folder))
