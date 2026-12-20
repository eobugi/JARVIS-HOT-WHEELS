import io, json, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
from PIL import Image
from jarvis_hw import collection_ocr_v314 as m

class V310(unittest.TestCase):
    def test_overlap_coverage(self):
        for w,h in [(2,2),(11,15),(916,1178)]:
            a=m.tiles((w,h)); self.assertEqual(len(a),4)
            for x,y in [(0,0),(w-1,0),(0,h-1),(w-1,h-1),(w//2,h//2)]:
                self.assertTrue(any(l<=x<r and t<=y<b for l,t,r,b in a))
    def test_invalid(self):
        with self.assertRaises(ValueError): m.tiles((1,5))
class V311(unittest.TestCase):
    def test_profiles(self):
        im=Image.new('RGB',(20,10),'gray')
        for p in ('gray','sharp','threshold','invert','tile'):
            out=m.prepare(im,(2,3,12,8),p); s=2 if p=='tile' else 4
            self.assertEqual(out.size,(10*s+24,5*s+24));self.assertEqual(out.mode,'L');self.assertEqual(out.getpixel((0,0)),255)
    def test_invalid(self):
        im=Image.new('RGB',(10,10))
        for box,p in [((0,0,11,10),'gray'),((0,0,10,10),'unknown')]:
            with self.assertRaises(ValueError): m.prepare(im,box,p)
class V312(unittest.TestCase):
    def test_mapping_and_raw(self):
        buf=io.BytesIO();Image.new('RGB',(100,80)).save(buf,format='PNG');blob=buf.getvalue()
        with tempfile.TemporaryDirectory() as d, patch.object(m.subprocess,'run',return_value=SimpleNamespace(stdout=b'raw',stderr=b'')),patch.object(m,'decode_tsv',return_value=[{'lines':[{'text':'test','confidence':.9,'box':[0,0,1,1]}]}]):
            root=Path(d);r=m.read_job(('job',blob,(10,20,60,60),'gray'),root,'fake');self.assertEqual(r['lines'][0]['box'],[.1,.25,.6,.75]);self.assertEqual(r['raw_sha256'],m.sha(b'raw'));self.assertEqual((root/'job.tsv').read_bytes(),b'raw')
class V313(unittest.TestCase):
    def test_no_score_multiplication_or_approval(self):
        c=dict(name='Example',score=.8,sources=['test'],scope_evidence=[],evidence=[])
        rescue=SimpleNamespace(combine=lambda _:dict(candidates=[c],excluded_scope=[]));r=m.suggest(rescue,[dict(id='a',lines=[]),dict(id='b',lines=[])])
        self.assertEqual(r['candidates'][0]['score'],.8);self.assertEqual(len(r['candidates'][0]['reads']),2);self.assertFalse(r['confirmed']);self.assertFalse(r['pricing_approved'])
    def test_scope_and_empty(self):
        c=dict(name='Example',score=.9,sources=[],scope_evidence=['test'],evidence=[])
        self.assertEqual(m.suggest(SimpleNamespace(combine=lambda _:dict(candidates=[],excluded_scope=[c])),[dict(id='a',lines=[])])['status'],'scope_review')
        self.assertEqual(m.suggest(None,[])['status'],'no_candidate')
class V314(unittest.TestCase):
    def test_separate_benchmark(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);(p/'photos').mkdir();Image.new('RGB',(20,20)).save(p/'photos'/'a.webp');(p/'cat').write_text('fake');(p/'refs').write_text(json.dumps([dict(photo=1,box=[0,0,10,10],manual_reference='Example',result=dict(candidates=[]))]))
            def read(j,*_):return dict(id=j[0],profile=j[3],lines=[])
            def suggestion(*_):return dict(candidates=[dict(name='Example')],excluded_scope=[],status='manual_review_only')
            with patch.object(m,'read_job',side_effect=read),patch.object(m,'Catalog'),patch.object(m,'Rescue'),patch.object(m,'suggest',side_effect=suggestion),patch.object(m.subprocess,'run',return_value=SimpleNamespace(stdout=b'fake engine\n')):
                result=m.run(p/'photos',p/'refs',p/'cat',p/'out');self.assertEqual(result['top1'],1);self.assertEqual(result['automatic_candidate_lines'],0);self.assertFalse(json.loads((p/'out'/'report.json').read_text())['independent_holdout'])
