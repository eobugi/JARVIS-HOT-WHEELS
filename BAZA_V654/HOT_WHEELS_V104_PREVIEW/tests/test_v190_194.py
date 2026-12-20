import json,subprocess,sys
from types import SimpleNamespace
from unittest.mock import patch
from test_v185_189 import Fixture
from jarvis_hw import line_ocr_v190 as o,line_geometry_v191 as g,line_compare_v192 as c,line_diagnostics_v193 as d,line_replay_v194 as r
from jarvis_hw.transfer import encoded
from jarvis_hw.crop_geometry_v186 import map_lines as baseline_map

class Sample(Fixture):
    def trial(self):
        if not self.folder.exists():self.build()
        b=json.loads((self.folder/'bundle.json').read_text());raw=self.raw(b);out=self.root/'trial'
        def fake(args,**kw):
            if '--version' in args:return SimpleNamespace(stdout=b'tesseract fixture\n')
            self.assertEqual(args[args.index('--psm')+1],'7');return subprocess.CompletedProcess(args,0,raw,b'')
        with patch.object(o.subprocess,'run',side_effect=fake):o.execute(self.blob,self.report,self.folder,out)
        return out
    def pair(self):
        a=self.result();b=self.trial();return baseline_map(self.blob,self.report,self.folder,a),g.map_lines(self.blob,self.report,self.folder,b)

class V190(Sample):
    def test_mode(self):
        out=self.trial();_,meta,rows=o.load_result(self.blob,self.report,self.folder,out);self.assertEqual(meta['psm'],7);self.assertEqual(len(rows),6)
    def test_tamper(self):
        out=self.trial();(out/'raw.tsv').write_bytes(b'changed');self.assertRaises(ValueError,o.load_result,self.blob,self.report,self.folder,out)
    def test_mode_tamper(self):
        out=self.trial();p=out/'metadata.json';m=json.loads(p.read_bytes());m['psm']=11;p.write_bytes(encoded(m));self.assertRaises(ValueError,o.load_result,self.blob,self.report,self.folder,out)
    def test_no_overwrite(self):
        out=self.trial();self.assertRaises(FileExistsError,o.execute,self.blob,self.report,self.folder,out)
class V191(Sample):
    def test_mapping(self):
        a,b=self.pair();self.assertEqual(a['lines'],b['lines']);self.assertEqual(a['bundle_sha256'],b['bundle_sha256']);self.assertNotEqual(a['ocr_metadata_sha256'],b['ocr_metadata_sha256'])
    def test_flags(self):
        _,b=self.pair();self.assertFalse(b['automatic_promotion']);self.assertTrue(b['correlated_modes'])
class V192(Sample):
    def test_same(self):
        a,b=self.pair();v=c.compare(self.blob,self.report,a,b,self.reference());self.assertEqual((v['baseline_exact'],v['trial_exact'],v['gained'],v['lost']),(1,1,0,0))
    def test_different_bundle(self):
        a,b=self.pair();b['bundle_sha256']='bad';self.assertRaises(ValueError,c.compare,self.blob,self.report,a,b,self.reference())
    def test_loss(self):
        a,b=self.pair();b['lines']=[];v=c.compare(self.blob,self.report,a,b,self.reference());self.assertEqual(v['lost'],1);self.assertEqual(v['gained'],0)
    def test_gain(self):
        a,b=self.pair();a['lines']=[];v=c.compare(self.blob,self.report,a,b,self.reference());self.assertEqual(v['gained'],1)
class V193(Sample):
    def test_categories(self):
        for text,kind in [([], 'no_text'),(['example racer'],'exact'),(['Other Racer'],'token_overlap'),(['Examples Racers'],'no_exact_token_overlap')]:self.assertEqual(d.category('Example Racer',text),kind)
    def test_totals(self):
        a,b=self.pair();v=d.summarize(c.compare(self.blob,self.report,a,b,self.reference()));self.assertFalse(v['causal_explanation_verified']);self.assertTrue(all(sum(side.values())==2 for m in v['by_mode'].values() for side in m.values()))
class V194(Sample):
    def test_replay(self):
        a=self.result();b=self.trial();args=(self.blob,self.report,self.folder,a,b,self.reference());self.assertEqual(r.replay(*args),r.replay(*args));self.assertFalse(r.replay(*args)['independence_verified'])
    def test_cli(self):
        a=self.result();b=self.trial();p=self.root/'p.png';p.write_bytes(self.blob);rp=self.root/'report.json';rp.write_bytes(encoded(self.report));ref=self.root/'ref.json';ref.write_bytes(encoded(self.reference()));out=self.root/'out.json';cmd=[sys.executable,'-m','jarvis_hw.line_replay_v194','--photo',str(p),'--report',str(rp),'--bundle',str(self.folder),'--baseline',str(a),'--trial',str(b),'--reference',str(ref),'--out',str(out)];subprocess.run(cmd,check=True,capture_output=True);self.assertEqual(json.loads(out.read_bytes())['comparison']['trial_exact'],1);self.assertNotEqual(subprocess.run(cmd,capture_output=True).returncode,0)
