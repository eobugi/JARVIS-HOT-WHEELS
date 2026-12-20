import hashlib,json,tempfile,unittest,io
from pathlib import Path
from PIL import Image
from jarvis_hw.rank import Catalog,key
from jarvis_hw.evidence import FLAGS,combine,manual_regions,report
from jarvis_hw.spatial import auto_regions
from jarvis_hw.evaluate import evaluate
from jarvis_hw.workflow import execute
CAT=Path(__file__).resolve().parents[2]/'KATALOGI/JARVIS_HOT_WHEELS_KATALOG_1_64_V26.zip'
CATALOG=Catalog(CAT)
def obs(text,box=(.1,.1,.4,.15),confidence=.9,tile='full'):
    return dict(text=text,box=list(box),confidence=confidence,tile=tile)
def scan(observations,digest='a'*64):
    return dict(schema='jarvis-label-scan-v1',source_sha256=digest,width=100,height=100,observations=observations,**FLAGS)
def regions(s): return dict(source_sha256=s['source_sha256'],regions=[dict(id='A',box=[0,0,.5,.5]),dict(id='B',box=[.5,0,1,.5])])
class V27(unittest.TestCase):
    def top(self,s): return CATALOG.rank(s)['candidates'][0]['name']
    def test_generic(self):
        for s in ['BATMAN','Hot Wheels','Mattel','race day']: self.assertFalse(CATALOG.rank(s)['candidates'])
    def test_porsche(self): self.assertEqual(self.top('PORSCHE STI CARRERA R$ 2.7'),'Porsche 911 Carrera RS 2.7')
    def test_year(self): self.assertEqual(self.top('2018 RONDA CIVIC TYPER'),'2018 Honda Civic Type R')
    def test_year_exact(self): self.assertEqual(self.top('2018 Honda Civic Type R'),'2018 Honda Civic Type R')
    def test_scope(self):
        for t in ['Ferrari SF90 Stradale','FERRARI SFSO STRABALE']:
            r=CATALOG.rank(t);self.assertFalse(r['candidates']);self.assertEqual(r['excluded_scope'][0]['name'],'Ferrari SF90 Stradale')
    def test_century(self):
        self.assertNotEqual(key('1918 Honda Civic Type R'),key('2018 Honda Civic Type R'))
    def test_exact(self): self.assertEqual(self.top('Porsche 911 Carrera RS 2.7'),'Porsche 911 Carrera RS 2.7')
    def test_no_mutation(self):
        r=CATALOG.rank('Honda Civic Type R');r['candidates'].clear();self.assertTrue(CATALOG.rank('Honda Civic Type R')['candidates'])
    def test_provenance(self): self.assertTrue(CATALOG.rank('Porsche 911 Carrera RS 2.7')['candidates'][0]['sources'])
class V28(unittest.TestCase):
    def test_assign(self):
        s=scan([obs('Honda Civic Type R'),obs('Ferrari SF90 Stradale',(.6,.1,.9,.15)),obs('x',(.1,.8,.2,.9))]); g,u=manual_regions(s,regions(s));self.assertEqual([len(x[2]) for x in g],[1,1]);self.assertEqual(len(u),1)
    def test_wrong_hash(self):
        s=scan([]);r=regions(s);r['source_sha256']='b'*64
        with self.assertRaises(ValueError):manual_regions(s,r)
    def test_overlap(self):
        s=scan([obs('Honda Civic Type R')]);r=regions(s);r['regions'][1]['box']=[0,0,.6,.6];g,u=manual_regions(s,r);self.assertEqual(u[0]['reason'],'overlap')
    def test_duplicate_score(self):
        o=dict(obs('Honda Civic Type R'),id='O1'); a=combine(CATALOG,[o]);b=combine(CATALOG,[o,dict(o,id='O2',tile='tile1')]);self.assertEqual(a['candidates'][0]['score'],b['candidates'][0]['score']);self.assertEqual(len(b['candidates'][0]['evidence']),2)
    def test_scope_status(self): self.assertEqual(combine(CATALOG,[dict(obs('Ferrari SF90 Stradale'),id='O1')])['status'],'scope_review')
    def test_weak(self): self.assertEqual(combine(CATALOG,[dict(obs('PORSCHE STI CARRERA R$ 2.7'),id='O1')])['status'],'weak_evidence')
    def test_low_confidence(self): self.assertEqual(combine(CATALOG,[dict(obs('Honda Civic Type R',confidence=.2),id='O1')])['status'],'no_candidate')
    def test_join_fragments(self):
        a=dict(obs('Honda Civic',(.1,.1,.25,.15)),id='O1');b=dict(obs('Type R',(.26,.1,.4,.15)),id='O2')
        r=combine(CATALOG,[a,b],join_fragments=True);self.assertEqual(r['candidates'][0]['name'],'Honda Civic Type R');self.assertIn(['O1','O2'],[e['components'] for e in r['candidates'][0]['evidence']])
    def test_no_join_adjacent_rows(self):
        a=dict(obs('Honda Civic',(.1,.1,.25,.15)),id='O1');b=dict(obs('Type R',(.26,.3,.4,.35)),id='O2')
        r=combine(CATALOG,[a,b],join_fragments=True);self.assertFalse(any(o.get('components') for o in r['observations']))
    def test_flags(self): self.assertTrue(all(combine(CATALOG,[])[k] is False for k in FLAGS))
class V29(unittest.TestCase):
    def fixture(self):
        s=scan([obs('Porsche 911 Carrera RS 2.7'),obs('BATMAN',(.6,.1,.9,.15))]);g,u=manual_regions(s,regions(s));r=report(CATALOG,s,g,u,'manual_regions');ref=dict(source_sha256=s['source_sha256'],kind='synthetic',rows=[dict(id='A',expected='Porsche 911 Carrera RS 2.7'),dict(id='B',expected='Honda Civic Type R')]);return r,ref
    def test_metrics(self):
        r,ref=self.fixture();m=evaluate(r,ref);self.assertEqual((m['precision'],m['recall'],m['abstentions']),(1,.5,1));self.assertFalse(m['independence_verified'])
    def test_unknown(self):
        r,ref=self.fixture();ref['rows'][0]['expected']=None;m=evaluate(r,ref);self.assertIsNone(m['precision']);self.assertEqual(m['unknown_reference_proposals'],1)
    def test_wrong_reference(self):
        r,ref=self.fixture();ref['rows'][0]['expected']='Ford GT40';m=evaluate(r,ref);self.assertEqual(m['wrong_proposals'],1);self.assertEqual(m['precision'],0)
    def test_missing_region(self):
        r,ref=self.fixture();ref['rows'].pop()
        with self.assertRaises(ValueError):evaluate(r,ref)
    def test_unlabeled_provenance(self):
        r,ref=self.fixture();ref['kind']='independent'
        with self.assertRaises(ValueError):evaluate(r,ref)
class V30(unittest.TestCase):
    def test_merge_overlap(self):
        g,u=auto_regions(scan([obs('Honda Civic Type R'),obs('RONDA CIVIC TYPER',(.11,.1,.41,.15),tile='tile1')]));self.assertEqual(len(g),1);self.assertEqual(len(g[0][2]),2)
    def test_separate_same_name(self):
        g,u=auto_regions(scan([obs('Honda Civic Type R'),obs('Honda Civic Type R',(.1,.3,.4,.35))]));self.assertEqual(len(g),2)
    def test_separate_conflict(self):
        g,u=auto_regions(scan([obs('Honda Civic Type R'),obs('Ferrari SF90 Stradale')]));self.assertEqual(len(g),2)
    def test_generic(self):
        g,u=auto_regions(scan([obs('BATMAN'),obs('Honda Civic Type R',confidence=.1)]));self.assertEqual(len(g),0);self.assertEqual(len(u),2)
    def test_bad_geometry(self):
        with self.assertRaises(ValueError):auto_regions(scan([obs('Honda Civic Type R',(.4,.1,.1,.15))]))
class V31(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);self.root=Path(self.temp.name);self.folder=self.root/'saved';self.folder.mkdir();f=io.BytesIO();Image.new('RGB',(100,100),'white').save(f,'PNG');blob=f.getvalue();s=scan([obs('Porsche 911 Carrera RS 2.7'),obs('<script>')],hashlib.sha256(blob).hexdigest());self.s=s
        data={'source.png':blob,'scan.json':json.dumps(s).encode(),'review.html':b'old'}
        for name,b in data.items():(self.folder/name).write_bytes(b)
        (self.folder/'evidence_hashes.json').write_text(json.dumps({n:hashlib.sha256(b).hexdigest() for n,b in data.items()}))
    def test_replay(self):
        out=self.root/'out';r=execute(self.folder,CAT,out);self.assertFalse(r['native_ocr_executed']);self.assertTrue((out/'report.json').exists());self.assertNotIn('<script>',(out/'review.html').read_text());self.assertIn('&lt;script&gt;',(out/'review.html').read_text());
        for line in (out/'MANIFEST.sha256').read_text().splitlines():
            h,n=line.split('  ');self.assertEqual(hashlib.sha256((out/n).read_bytes()).hexdigest(),h)
    def test_tamper(self):
        (self.folder/'scan.json').write_text('{}')
        with self.assertRaises(ValueError):execute(self.folder,CAT,self.root/'out')
        self.assertFalse((self.root/'out').exists())
    def test_no_overwrite(self):
        out=self.root/'out';out.mkdir();(out/'keep').write_text('yes')
        with self.assertRaises(FileExistsError):execute(self.folder,CAT,out)
        self.assertEqual((out/'keep').read_text(),'yes')
    def test_manual_metrics(self):
        rp=self.root/'regions.json';rp.write_text(json.dumps(regions(self.s)));ref=self.root/'reference.json';ref.write_text(json.dumps(dict(source_sha256=self.s['source_sha256'],kind='synthetic',rows=[dict(id='A',expected='Porsche 911 Carrera RS 2.7'),dict(id='B',expected=None)])));out=self.root/'out';execute(self.folder,CAT,out,rp,ref);m=json.loads((out/'metrics.json').read_text());self.assertEqual(m['correct_proposals'],1)
if __name__=='__main__':unittest.main()
