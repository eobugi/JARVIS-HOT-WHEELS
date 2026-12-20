import copy,io,json,os,tempfile,unittest,subprocess,sys
from pathlib import Path
from hashlib import sha256
from unittest.mock import patch
from PIL import Image
from test_v655_659 import photo,case
from jarvis_hw.dataset_v670 import parse
from jarvis_hw.dataset_v671 import read_local,image
from jarvis_hw.dataset_v672 import load,readiness
from jarvis_hw.dataset_v673 import save
from jarvis_hw.dataset_v674 import execute,main
from jarvis_hw.evaluation_v668 import seal,verify

class DatasetTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup); self.root=Path(self.tmp.name)
        (self.root/'images').mkdir()
        rows=[]
        for i,k in enumerate('abcd'):
            raw=photo(i); name=f'images/{k}.png'; (self.root/name).write_bytes(raw)
            rows.append(dict(case(k,raw,'cal' if i<2 else 'hold', 'A' if i%2==0 else None),file=name))
        raw=photo(19); (self.root/'images/ref.png').write_bytes(raw)
        self.spec=dict(schema='jarvis-hw-evaluation-1',calibration=rows[:2],holdout=rows[2:],references=[dict(file='images/ref.png',sha256=sha256(raw).hexdigest(),parent_sha256='1'*64,collection_id='refs',source='synthetic',variant='A',reviewed=True)],thresholds=[.8],policy=dict(min_cases_per_class=1,min_collections_per_class=1))
        self.write()
    def write(self): (self.root/'dataset.json').write_text(json.dumps(self.spec),encoding='utf8')
    def parse(self): return parse(json.dumps(self.spec).encode())
    def test_schema(self): self.assertEqual(self.parse(),self.spec)
    def test_duplicate_key(self):
        with self.assertRaisesRegex(ValueError,'duplicate'): parse(b'{"schema":1,"schema":2}')
    def test_nonfinite(self):
        with self.assertRaisesRegex(ValueError,'nonfinite'): parse(b'{"a":NaN}')
    def test_prediction_injection(self):
        self.spec['calibration'][0]['result']={}
        with self.assertRaises(ValueError): self.parse()
    def test_huge_threshold(self):
        self.spec['thresholds']=[10**400]
        with self.assertRaises(ValueError): self.parse()
    def test_surrogate_path(self):
        self.spec['calibration'][0]['file']='bad\ud800.png'
        with self.assertRaises(ValueError): self.parse()
    def test_invalid_policy(self):
        self.spec['policy']['distance']=True
        with self.assertRaises(ValueError): self.parse()
    def test_review_required(self):
        self.spec['holdout'][0]['label_reviewed']=False
        with self.assertRaises(ValueError): self.parse()
    def test_local_read(self): self.assertEqual(read_local(self.root,'images/a.png',20000),photo(0))
    def test_escape(self):
        for p in ('../etc/passwd','/etc/passwd','images/../dataset.json','images//a.png','images\\a.png'):
            with self.subTest(p=p),self.assertRaises(ValueError): read_local(self.root,p,20000)
    def test_symlink(self):
        (self.root/'alias').symlink_to(self.root/'images',target_is_directory=True)
        (self.root/'alias.png').symlink_to(self.root/'images/a.png')
        for p in ('alias/a.png','alias.png'):
            with self.subTest(p=p),self.assertRaises(OSError): read_local(self.root,p,20000)
    def test_fifo(self):
        os.mkfifo(self.root/'fifo')
        with self.assertRaises(ValueError): read_local(self.root,'fifo',20000)
    def test_read_limit(self):
        with self.assertRaises(ValueError): read_local(self.root,'images/a.png',10)
    def test_image_hash(self):
        with self.assertRaisesRegex(ValueError,'hash mismatch'): image(self.root,'images/a.png','0'*64)
    def test_animated_image(self):
        a=Image.new('RGB',(16,16),'red'); b=Image.new('RGB',(16,16),'blue'); raw=io.BytesIO(); a.save(raw,format='GIF',save_all=True,append_images=[b],duration=100); data=raw.getvalue(); (self.root/'animated.gif').write_bytes(data)
        with self.assertRaisesRegex(ValueError,'frames'): image(self.root,'animated.gif',sha256(data).hexdigest())
    def test_corrupt_image(self):
        raw=b'not an image'; (self.root/'broken.png').write_bytes(raw)
        with self.assertRaises(OSError): image(self.root,'broken.png',sha256(raw).hexdigest())
    def test_load(self):
        d=load(self.root); self.assertEqual(d['manifest_sha256'],sha256((self.root/'dataset.json').read_bytes()).hexdigest()); self.assertEqual(len(d['images']),4); self.assertNotIn('file',d['calibration'][0])
    def test_duplicate_case(self):
        self.spec['holdout'][0]['id']='a'; self.write()
        with self.assertRaisesRegex(ValueError,'duplicate case'): load(self.root)
    def test_preflight(self):
        r=readiness(load(self.root)); self.assertTrue(verify(r)); self.assertTrue(r['report']['ready']); self.assertFalse(r['report']['recognition_executed'])
    def test_budget(self):
        self.spec['policy']['max_comparisons']=10; self.write()
        with self.assertRaisesRegex(ValueError,'combined comparison'): readiness(load(self.root))
    def test_default_no_recognition(self):
        with patch('jarvis_hw.dataset_v674.evaluate') as ev:
            self.assertTrue(execute(self.root)['report']['ready']); ev.assert_not_called()
    def test_block_insufficient(self):
        self.spec['policy']['min_cases_per_class']=2; self.write()
        with patch('jarvis_hw.dataset_v674.evaluate') as ev:
            self.assertFalse(execute(self.root,run=True)['report']['ready']); ev.assert_not_called()
    def test_real_run(self):
        r=execute(self.root,run=True); self.assertTrue(verify(r)); inner=r['report']['experiment']; self.assertTrue(verify(inner)); self.assertIn(inner['report']['status'],('no_threshold','experiment_completed')); self.assertFalse(r['report']['accuracy_verified'])
    def test_save_no_overwrite(self):
        p=self.root/'report.json'; e=seal({'status':'test'}); save(e,p); self.assertEqual(json.loads(p.read_bytes()),e)
        with self.assertRaises(FileExistsError): save(seal({'status':'other'}),p)
        self.assertEqual(json.loads(p.read_bytes()),e); self.assertFalse(list(self.root.glob('.jarvis-report-*')))
    def test_invalid_report(self):
        p=self.root/'bad.json'; e=seal({}); e['report']['change']=1
        with self.assertRaises(ValueError): save(e,p)
        self.assertFalse(p.exists())
    def test_cli(self):
        p=self.root/'cli.json'; args=[sys.executable,'-B','-m','jarvis_hw.dataset_v674',str(self.root),'--output',str(p)]
        r=subprocess.run(args,capture_output=True,text=True,timeout=30); self.assertEqual(r.returncode,0,r.stderr); self.assertTrue(verify(json.loads(p.read_bytes())))
        r=subprocess.run(args,capture_output=True,text=True,timeout=30); self.assertEqual(r.returncode,2)
