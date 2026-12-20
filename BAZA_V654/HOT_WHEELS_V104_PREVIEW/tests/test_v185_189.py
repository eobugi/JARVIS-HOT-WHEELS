import json,os,sys,subprocess,copy,unittest,shutil
from unittest.mock import patch
from types import SimpleNamespace
from test_v180_184 import Sample
from jarvis_hw import crop_ocr_v185 as o,crop_geometry_v186 as g,crop_metrics_v187 as m,crop_consensus_v188 as c
from jarvis_hw.workflow import digest
from jarvis_hw.transfer import encoded
from jarvis_hw.evidence import FLAGS
from jarvis_hw.rank import Catalog

class Fixture(Sample):
    def raw(self,b):
        rows=['level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext']
        for i,f in enumerate(b['files'],1):
            w,h=f['size'];rows.append(f'1\t{i}\t0\t0\t0\t0\t0\t0\t{w}\t{h}\t-1\t')
            if f['region']=='L1':
                rows.append(f'5\t{i}\t1\t1\t1\t1\t{w//4}\t{h//4}\t{w//4}\t{h//4}\t80\tExample Racer')
        return ('\n'.join(rows)+'\n').encode()
    def result(self):
        b=self.build();raw=self.raw(b);out=self.root/'ocr'
        def fake(args,**kw):
            if '--version' in args:return SimpleNamespace(stdout=b'tesseract fixture\n')
            return subprocess.CompletedProcess(args,0,raw,b'')
        with patch.object(o.subprocess,'run',side_effect=fake):o.execute(self.blob,self.report,self.folder,out)
        return out
    def mapped(self):return g.map_lines(self.blob,self.report,self.folder,self.result())
    def reference(self):return dict(schema='jarvis-label-reference-v42',kind='development',source_sha256=digest(self.blob),photo_sha256=digest(self.blob),width=240,height=120,rows=[dict(id='ref1',expected='Example Racer',box=[0,0,.49,.5]),dict(id='ref2',expected='Other Racer',box=[.5,.5,1,1])])

class V185(Fixture):
    def test_raw(self):out=self.result();b,meta,rows=o.load_result(self.blob,self.report,self.folder,out);self.assertEqual(meta['images'],6);self.assertEqual(meta['lines'],3);self.assertFalse(meta['apple_vision'])
    def test_tamper(self):out=self.result();(out/'raw.tsv').write_bytes(b'x');self.assertRaises(ValueError,o.load_result,self.blob,self.report,self.folder,out)
    def test_changed_metadata(self):out=self.result();p=out/'metadata.json';d=json.loads(p.read_bytes());d['lines']=100;p.write_bytes(encoded(d));self.assertRaises(ValueError,o.load_result,self.blob,self.report,self.folder,out)
    def test_no_overwrite(self):out=self.result();self.assertRaises(FileExistsError,o.execute,self.blob,self.report,self.folder,out)
    def test_bad_tsv(self):b=self.build();self.assertRaises(ValueError,o.decode_tsv,b'bad',b['files'])
    def test_missing_pages(self):b=self.build();self.assertRaises(ValueError,o.decode_tsv,self.raw(b),b['files']+[dict(file='missing',size=[1,1])])

class V186(Fixture):
    def test_project(self):self.assertEqual(g.project([0,0,1,1],[10,20,30,40],100,100),[.1,.2,.3,.4])
    def test_invalid_box(self):self.assertRaises(ValueError,g.project,[0,0,1.1,1],[10,20,30,40],100,100)
    def test_invalid_bounds(self):self.assertRaises(ValueError,g.project,[0,0,1,1],[10,20,130,40],100,100)
    def test_correlated(self):d=self.mapped();self.assertEqual(len(d['lines']),3);self.assertTrue(d['correlated_modes']);self.assertEqual(len({x['id'] for x in d['lines']}),3);self.assertFalse(d['automatic_promotion'])

class V187(Fixture):
    def test_exact(self):d=m.evaluate(self.blob,self.report,self.mapped(),self.reference());self.assertEqual(d['any_mode_exact'],1);self.assertEqual(d['labels'],2);self.assertEqual(d['by_mode']['original']['exact_labels'],1);self.assertFalse(d['recognition_accuracy_measured'])
    def test_no_guess(self):d=self.mapped();d['lines'][0]['text']='Examp1e Racer';r=m.evaluate(self.blob,self.report,d,self.reference());self.assertEqual(r['by_mode']['original']['exact_labels'],0)
    def test_ambiguous(self):d=self.mapped();r=self.reference();r['rows'][1]['box']=r['rows'][0]['box'];a=m.evaluate(self.blob,self.report,d,r);self.assertEqual(a['any_mode_exact'],0);self.assertEqual(a['by_mode']['original']['unassigned_lines'],1)
    def test_wrong_ref(self):d=self.mapped();r=self.reference();r['photo_sha256']='0'*64;self.assertRaises(ValueError,m.evaluate,self.blob,self.report,d,r)
    def test_duplicate(self):d=self.mapped();d['lines'].append(d['lines'][0]);self.assertRaises(ValueError,m.evaluate,self.blob,self.report,d,self.reference())

class V188(Fixture):
    def test_review(self):r=c.inspect(self.mapped(),Catalog(self.cat));self.assertEqual(r['rows'][0]['state'],'review_only');self.assertEqual(len(r['rows'][0]['options'][0]['modes']),3);self.assertFalse(r['rows'][0]['confirmed']);self.assertFalse(r['independent_votes'])
    def test_conflict(self):d=self.mapped();d['lines'][0]['text']='Other Racer';r=c.inspect(d,Catalog(self.cat));self.assertEqual(r['rows'][0]['state'],'conflict');self.assertEqual({x['scope'] for x in r['rows'][0]['options']},{'eligible','excluded'})
    def test_empty(self):d=self.mapped();d['lines']=[];r=c.inspect(d,Catalog(self.cat));self.assertTrue(all(x['state']=='no_exact_match' for x in r['rows']))
    def test_excluded(self):d=self.mapped();d['lines'][0]['text']='Other Racer';d['lines']=d['lines'][:1];r=c.inspect(d,Catalog(self.cat));self.assertEqual(r['rows'][0]['options'][0]['scope'],'excluded')

class V189(Fixture):
    def test_cli_analyze(self):
        out=self.result();photo=self.root/'photo.png';photo.write_bytes(self.blob);r=self.root/'r.json';r.write_bytes(encoded(self.report));ref=self.root/'ref.json';ref.write_bytes(encoded(self.reference()));dest=self.root/'result.json';args=[sys.executable,'-m','jarvis_hw.crop_experiment_v189','analyze','--photo',str(photo),'--report',str(r),'--bundle',str(self.folder),'--ocr-dir',str(out),'--reference',str(ref),'--catalog',str(self.cat),'--out',str(dest)];subprocess.run(args,check=True,capture_output=True);d=json.loads(dest.read_bytes());self.assertEqual(d['metrics']['any_mode_exact'],1);self.assertNotEqual(subprocess.run(args,capture_output=True).returncode,0)
    def test_help(self):r=subprocess.run([sys.executable,'-m','jarvis_hw.crop_experiment_v189','--help'],capture_output=True,check=True);self.assertIn(b'analyze',r.stdout)
