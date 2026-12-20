import io,json,os,subprocess,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image,ImageDraw
from jarvis_hw import study_freeze_v195 as f, study_seal_v196 as s, study_capture_v197 as c, study_score_v198 as m
from jarvis_hw.workflow import digest,read_input
from jarvis_hw.transfer import encoded
from jarvis_hw.holdout_v48 import SCHEMA

def photo(seed):
    import random
    rng=random.Random(seed);im=Image.new('RGB',(90,80));im.putdata([(rng.randrange(256),rng.randrange(256),rng.randrange(256)) for _ in range(90*80)]);b=io.BytesIO();im.save(b,'PNG');return b.getvalue()
def ref(blob):
    return dict(schema=SCHEMA,region_kind='label_reference',source_sha256=digest(blob),width=90,height=80,kind='synthetic',reviewer_note='synthetic unit test only, not independent evidence',complete_review=True,regions=[dict(id='A',box=[0,0,.7,.7],expected='Ford GT'),dict(id='B',box=[.8,.8,1,1],expected=None)])

def fixture(engine,p):
    if engine=='vision':raw=encoded([dict(file='input.png',lines=[dict(text='Ford GT',confidence=.9,box=[.1,.1,.4,.4])],error=None)])
    else:raw=b'level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext\n1\t1\t0\t0\t0\t0\t0\t0\t90\t80\t-1\t\n5\t1\t1\t1\t1\t1\t9\t8\t20\t16\t90\tFord\n'
    return raw,b'','fixture-v1',0

class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan=f.freeze();cls.anchor=digest(encoded(cls.plan));cls.pairs=[(b,ref(b)) for b in (photo(1),photo(2))];cls.seal=s.seal(cls.plan,cls.anchor,cls.pairs);cls.sh=digest(encoded(cls.seal))
    def setUp(self):self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.p=Path(self.tmp.name)
    def run_capture(self,i,e,**kw):
        opts=dict(confirm=True,fixture=fixture);opts.update(kw);p=self.p/f'{i}-{e}';c.capture(self.plan,self.anchor,self.seal,self.sh,self.pairs,i,e,p,**opts);return p
    def all_captures(self):return [(self.run_capture(i,'tesseract'),self.run_capture(i,'vision')) for i in range(2)]

class V195(Base):
    def test_inventory(self):self.assertEqual(len(self.plan['fingerprints']),3);self.assertEqual(len(self.plan['known']),8);self.assertFalse(self.plan['independence_verified'])
    def test_anchor(self):
        with self.assertRaises(ValueError):f.verify(self.plan,'0'*64)
    def test_known(self):
        with self.assertRaises(ValueError):f.screen(self.plan,read_input(f.ROOT/f.DEV[0]))
    def test_near(self):
        b=self.pairs[0][0];im=Image.open(io.BytesIO(b));q=io.BytesIO();im.transpose(Image.Transpose.ROTATE_90).save(q,'PNG')
        with self.assertRaises(ValueError):f.screen(self.plan,q.getvalue(),self.seal['photos'][:1])
    def test_changed_policy(self):
        p=self.plan|{'policy':{}}
        with self.assertRaises(ValueError):f.verify(p,digest(encoded(p)))

class V196(Base):
    def test_canonical(self):
        im=Image.new('RGB',(20,10));ex=im.getexif();ex[274]=6;b=io.BytesIO();im.save(b,'JPEG',exif=ex);png,size=s.canonical(b.getvalue());self.assertEqual(size,[10,20]);self.assertEqual(len(Image.open(io.BytesIO(png)).getexif()),0)
    def test_minimum(self):
        with self.assertRaises(ValueError):s.seal(self.plan,self.anchor,self.pairs[:1])
    def test_duplicate(self):
        with self.assertRaises(ValueError):s.seal(self.plan,self.anchor,self.pairs[:1]*2)
    def test_changed_ref(self):
        p=list(self.pairs);b,r=p[0];p[0]=(b,r|{'reviewer_note':'changed'})
        with self.assertRaises(ValueError):s.check(self.plan,self.anchor,self.seal,self.sh,p)
    def test_mixed(self):
        p=list(self.pairs);b,r=p[0];p[0]=(b,r|{'kind':'independent_unverified'})
        with self.assertRaises(ValueError):s.seal(self.plan,self.anchor,p)
    def test_nonprospective(self):
        p=list(self.pairs);b,r=p[0];p[0]=(b,r|{'kind':'development'})
        with self.assertRaises(ValueError):s.seal(self.plan,self.anchor,p)

class V197(Base):
    def test_capture_fixture(self):
        p=self.run_capture(0,'vision');meta,lines=c.load(self.seal,self.sh,0,'vision',p);self.assertEqual(lines[0]['text'],'Ford GT');self.assertFalse(meta['native_vision_claim'])
    def test_fixture_provenance(self):
        pairs=[(b,r|{'kind':'independent_unverified'}) for b,r in self.pairs];sealed=s.seal(self.plan,self.anchor,pairs)
        with self.assertRaises(ValueError):c.capture(self.plan,self.anchor,sealed,digest(encoded(sealed)),pairs,0,'vision',self.p/'fake',confirm=True,fixture=fixture)
    def test_tess(self):
        p=self.run_capture(0,'tesseract');self.assertEqual(c.load(self.seal,self.sh,0,'tesseract',p)[1][0]['text'],'Ford')
    def test_consent(self):
        with self.assertRaises(ValueError):self.run_capture(0,'vision',confirm=False)
    def test_mac_guard(self):
        with patch.object(c.platform,'system',return_value='Linux'):
            with self.assertRaises(RuntimeError):self.run_capture(0,'vision',fixture=None,after_priority=True)
    def test_priority_guard(self):
        with patch.object(c.platform,'system',return_value='Darwin'):
            with self.assertRaises(RuntimeError):self.run_capture(0,'vision',fixture=None)
    def test_tamper(self):
        p=self.run_capture(0,'vision');(p/'raw.bin').write_bytes(b'[]')
        with self.assertRaises(ValueError):c.load(self.seal,self.sh,0,'vision',p)
    def test_failed_raw(self):
        with self.assertRaises(RuntimeError):self.run_capture(0,'vision',fixture=lambda e,p:(b'bad',b'err','v',1))
        self.assertEqual((self.p/'0-vision/raw.bin').read_bytes(),b'bad');self.assertFalse((self.p/'0-vision/metadata.json').exists())
    def test_no_overwrite(self):
        self.run_capture(0,'vision')
        with self.assertRaises(FileExistsError):self.run_capture(0,'vision')
    def test_wrong_input(self):
        p=self.run_capture(0,'vision')
        with self.assertRaises(ValueError):c.load(self.seal,self.sh,1,'vision',p)
    def test_bad_geometry(self):
        raw=encoded([dict(file='input.png',lines=[dict(text='x',confidence=.9,box=[0,0,1.1,1])])])
        with self.assertRaises(ValueError):c.decode('vision',raw,[90,80])

class V198(Base):
    def test_paired(self):
        d=m.compare(self.plan,self.anchor,self.seal,self.sh,self.pairs,self.all_captures());self.assertEqual(d['totals'],dict(labels=2,baseline_exact=0,trial_exact=2,gained=2,lost=0));self.assertEqual(d['mode'],'fixture');self.assertEqual(d['kind'],'synthetic');self.assertFalse(d['recognition_accuracy_measured'])
    def test_incomplete(self):
        with self.assertRaises(ValueError):m.compare(self.plan,self.anchor,self.seal,self.sh,self.pairs,[])
    def test_ambiguity(self):
        r=self.pairs[0][1].copy();r['regions']=r['regions']+[dict(id='C',box=[0,0,.7,.7],expected='Ford GT')];q=m.measure(r,[dict(text='Ford GT',box=[.1,.1,.2,.2])]);self.assertEqual(q['unassigned'],1);self.assertFalse(any(q['hits'].values()))
    def test_mixed_versions(self):
        caps=self.all_captures();p=caps[1][1]/'metadata.json';d=json.loads(p.read_bytes());d['engine_version']='different';p.write_bytes(encoded(d))
        with self.assertRaises(ValueError):m.compare(self.plan,self.anchor,self.seal,self.sh,self.pairs,caps)

class V199(Base):
    def test_cli_freeze(self):
        p=self.p/'plan.json';r=subprocess.run([sys.executable,'-m','jarvis_hw.study_operator_v199','freeze','--out',str(p)],capture_output=True,check=True,timeout=20);self.assertEqual(r.stdout.decode().strip(),self.anchor);self.assertEqual(json.loads(p.read_bytes()),self.plan)
    def test_cli_annotation(self):
        p=self.p/'p.png';p.write_bytes(self.pairs[0][0]);q=self.p/'a.html';subprocess.run([sys.executable,'-m','jarvis_hw.study_operator_v199','annotate',str(p),'--out',str(q)],check=True,timeout=20);self.assertIn(SCHEMA,q.read_text());self.assertNotIn('Ford GT',q.read_text())
