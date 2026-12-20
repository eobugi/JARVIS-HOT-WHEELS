import copy,io,json,tempfile,unittest
from pathlib import Path
from PIL import Image,ImageDraw
from jarvis_hw import holdout_protocol_v110 as h,ocr_diagnostics_v111 as d,orphan_review_v112 as o,targeted_capture_v113 as c,segment_eval_v114 as e
from jarvis_hw.workflow import digest
from jarvis_hw.transfer import encoded
from jarvis_hw.evidence import FLAGS
from jarvis_hw.holdout_v48 import SCHEMA
from jarvis_hw.rank import Catalog


def img(seed=1,size=(320,240),fmt='PNG'):
    import random
    random.seed(seed);im=Image.new('RGB',size,'white');draw=ImageDraw.Draw(im)
    for _ in range(35):
        x=random.randrange(size[0]-15);y=random.randrange(size[1]-15);draw.rectangle((x,y,x+14,y+14),fill=tuple(random.randrange(256) for _ in range(3)))
    out=io.BytesIO();im.save(out,fmt);return out.getvalue()


def ref(blob,regions=(),kind='independent_unverified',schema=SCHEMA,region_kind='label_reference'):
    with Image.open(io.BytesIO(blob)) as p:w,hh=p.size
    return dict(schema=schema,source_sha256=digest(blob),width=w,height=hh,kind=kind,region_kind=region_kind,reviewer_note='Synthetic fixture',complete_review=True,regions=list(regions))


def pair(blob=None):
    blob=blob or img(); obs=[dict(text='Blue Falcon',tile='tile1',confidence=.95,box=[.1,.1,.4,.15]),dict(text='noise text',tile='tile2',confidence=.4,box=[.6,.6,.8,.65]),dict(text='Vertical label',tile='tile2',confidence=.8,box=[.9,.2,.93,.6])]
    s=dict(schema='jarvis-label-scan-v1',source_sha256=digest(blob),width=320,height=240,observations=obs,**FLAGS)
    a=[dict(x,id=f'O{i+1:05d}') for i,x in enumerate(obs)];r=dict(source_sha256=s['source_sha256'],width=320,height=240,rows=[dict(id='L1',box=a[1]['box'],status='no_candidate',observations=[a[1]],candidates=[])],unassigned=[dict(a[0],reason='ambiguous_line'),dict(a[2],reason='vertical_or_square')],**FLAGS)
    return blob,s,r

class V110(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name);(self.root/'code').write_text('v1');self.a=img();self.b=img(2);self.freeze=h.freeze(self.root,['code'],[digest(self.a)],[self.a]);self.sha=digest(encoded(self.freeze))
    def tearDown(self):self.tmp.cleanup()
    def test_new(self):self.assertFalse(h.gate(self.root,self.freeze,self.sha,self.b,ref(self.b))['independence_verified'])
    def test_exact(self):
        with self.assertRaisesRegex(ValueError,'Known development'):h.gate(self.root,self.freeze,self.sha,self.a,ref(self.a))
    def test_resized_reencoded(self):
        with Image.open(io.BytesIO(self.a)) as im:
            out=io.BytesIO();im.resize((640,480)).save(out,'JPEG',quality=90)
        with self.assertRaisesRegex(ValueError,'Possible reused'):h.gate(self.root,self.freeze,self.sha,out.getvalue(),ref(out.getvalue()))
    def test_rotated(self):
        with Image.open(io.BytesIO(self.a)) as im:
            out=io.BytesIO();im.transpose(Image.Transpose.ROTATE_90).save(out,'PNG')
        with self.assertRaisesRegex(ValueError,'Possible reused'):h.gate(self.root,self.freeze,self.sha,out.getvalue(),ref(out.getvalue()))
    def test_code_change(self):
        (self.root/'code').write_text('v2')
        with self.assertRaisesRegex(ValueError,'changed'):h.gate(self.root,self.freeze,self.sha,self.b,ref(self.b))
    def test_frozen_hash(self):
        with self.assertRaisesRegex(ValueError,'Freeze hash'):h.gate(self.root,self.freeze,'0'*64,self.b,ref(self.b))
    def test_development_claim(self):
        with self.assertRaisesRegex(ValueError,'Prospective'):h.gate(self.root,self.freeze,self.sha,self.b,ref(self.b,kind='development'))
    def test_fixed_evaluation(self):
        import shutil,sys
        from jarvis_hw.holdout_protocol_v110 import evaluate
        # Actual source tree is frozen; temporary catalogue inside the same root.
        root=Path(h.__file__).resolve().parents[2]
        with tempfile.TemporaryDirectory(dir=root) as tmp:
            cat=Path(tmp)/'cat.csv';cat.write_text('name,source,status,reason\nBlue Falcon,test,eligible,\n')
            paths=[str(p.relative_to(root)) for p in Path(h.__file__).parent.glob('*.py')]+[str(cat.relative_to(root))]
            f=h.freeze(root,paths,[digest(self.a)],[self.a]);_,scan,_=pair(self.b)
            result=evaluate(root,f,digest(encoded(f)),scan,self.b,ref(self.b,[dict(id='R1',box=[.1,.1,.4,.15],expected='Blue Falcon')]),cat)
            self.assertFalse(result['independence_verified']);self.assertEqual(result['metrics']['v46']['summary']['eligible']['labels'],1)
    def test_unregistered(self):
        with self.assertRaisesRegex(ValueError,'Unregistered'):h.freeze(self.root,['code'],[digest(self.b)],[self.a])

class V111(unittest.TestCase):
    def setUp(self):self.blob,self.s,self.r=pair()
    def test_counts(self):
        x=d.audit(self.s,self.r);self.assertEqual((x['observations'],x['assigned'],x['unassigned']),(3,1,2));self.assertIsNone(x['physical_count'])
    def test_missing(self):
        self.r['unassigned'].pop()
        with self.assertRaisesRegex(ValueError,'lost'):d.audit(self.s,self.r)
    def test_double(self):
        self.r['unassigned'].append(self.r['unassigned'][0])
        with self.assertRaisesRegex(ValueError,'repeated'):d.audit(self.s,self.r)
    def test_text_tamper(self):
        self.r['unassigned'][0]['text']='Tampered'
        with self.assertRaises(ValueError):d.audit(self.s,self.r)
    def test_wrong_hash(self):
        self.r['source_sha256']='0'*64
        with self.assertRaises(ValueError):d.audit(self.s,self.r)

class V112(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();p=Path(self.tmp.name)/'cat.csv';p.write_text('name,source,status,reason\nBlue Falcon,test,eligible,\nVertical Label,test,excluded,\n');self.cat=Catalog(p);self.blob,self.s,self.r=pair()
    def tearDown(self):self.tmp.cleanup()
    def test_exact_scope(self):
        x=o.propose(self.s,self.r,self.cat);self.assertEqual([a['name'] for a in x['proposals']],['Blue Falcon']);self.assertFalse(x['automatic_promotion'])
    def test_low_confidence(self):
        self.s['observations'][0]['confidence']=self.r['unassigned'][0]['confidence']=.7;self.assertFalse(o.propose(self.s,self.r,self.cat)['proposals'])
    def test_near_name(self):
        self.s['observations'][0]['text']=self.r['unassigned'][0]['text']='Blue Falco';self.assertFalse(o.propose(self.s,self.r,self.cat)['proposals'])
    def test_overlap(self):
        self.r['rows'][0]['box']=self.r['unassigned'][0]['box'];x=o.propose(self.s,self.r,self.cat);self.assertFalse(x['proposals']);self.assertEqual(x['rejected'][0]['reason'],'existing_region_overlap')
    def test_duplicate(self):
        self.s['observations'].append(copy.deepcopy(self.s['observations'][0]));self.r['unassigned'].append(dict(self.r['unassigned'][0],id='O00004'));x=o.propose(self.s,self.r,self.cat);self.assertEqual(len(x['proposals']),1);self.assertEqual(x['rejected'][0]['reason'],'correlated_duplicate')

class V113(unittest.TestCase):
    def setUp(self):self.blob,self.s,self.r=pair()
    def test_limit(self):self.assertEqual(len(c.plan(self.s,self.r,1)['regions']),1)
    def test_orphan_budget(self):
        # Many empty rows must not entirely starve orphan capture.
        for i in range(8):
            x=.01+i*.1;y=.3;ob=dict(text='unreadable',tile='tile3',confidence=.4,box=[x,y,x+.03,y+.02]);self.s['observations'].append(ob)
            self.r['rows'].append(dict(id='L'+str(i+2),box=ob['box'],status='no_candidate',observations=[dict(ob,id=f'O{i+4:05d}')],candidates=[]))
        result=c.plan(self.s,self.r,4);self.assertTrue(any(x['anchor'].startswith('O') for x in result['regions']))
    def test_rotation(self):self.assertTrue(any(x['rotations']==[0,90,270] for x in c.plan(self.s,self.r)['regions']))
    def test_mapping(self):
        for rot,b in [(0,[.1,.2,.4,.5]),(90,[.2,.6,.5,.9]),(270,[.5,.1,.8,.4])]:
            for x,y in zip(c.source_box([0,0,320,240],rot,b,320,240),[.1,.2,.4,.5]):self.assertAlmostEqual(x,y)
    def test_render(self):
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)/'out';p=c.render(self.s,self.r,self.blob,out);self.assertTrue(p['files']);self.assertTrue(all(digest((out/f['file']).read_bytes())==f['sha256'] for f in p['files']));self.assertFalse(p['native_ocr_executed'])
            with self.assertRaises(ValueError):c.render(self.s,self.r,self.blob,out)
    def test_wrong_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):c.render(self.s,self.r,img(9),Path(tmp)/'out')
    def test_invalid_geometry(self):
        with self.assertRaises(ValueError):c.source_box([0,0,100,100],180,[0,0,1,1],320,240)

class V114(unittest.TestCase):
    def setUp(self):
        self.b=img();self.p=dict(schema='jarvis-visible-segments-v107',region_kind='visible_segment_proposal',source_sha256=digest(self.b),physical_count=None,regions=[dict(id='p1',box=[.1,.1,.4,.4],confirmed=False),dict(id='p2',box=[.5,.5,.8,.8],confirmed=False)],**FLAGS);self.ref=ref(self.b,[dict(id='r1',box=[.1,.1,.4,.4],expected=None),dict(id='r2',box=[.5,.5,.9,.9],expected=None)],kind='synthetic',schema=e.SCHEMA_VISIBLE,region_kind='visible_segment_reference')
    def test_metrics(self):
        r=e.evaluate(self.p,self.ref,self.b);self.assertEqual(r['metrics']['0.5']['matched'],2);self.assertEqual(r['metrics']['0.75']['matched'],1);self.assertIsNone(r['physical_count'])
    def test_wrong_kind(self):
        self.ref['region_kind']='package_reference'
        with self.assertRaises(ValueError):e.evaluate(self.p,self.ref,self.b)
    def test_wrong_photo(self):
        with self.assertRaises(ValueError):e.evaluate(self.p,self.ref,img(9))
    def test_no_proposals(self):
        self.p['regions']=[];r=e.evaluate(self.p,self.ref,self.b);self.assertEqual(r['metrics']['0.5']['recall'],0);self.assertIsNone(r['metrics']['0.5']['precision'])
    def test_annotation(self):
        page=e.annotation_page(self.b);self.assertIn(e.SCHEMA_VISIBLE,page);self.assertIn("region_kind:'visible_segment_reference'",page);self.assertNotIn('package_reference',page)
    def test_confirmed(self):
        self.p['regions'][0]['confirmed']=True
        with self.assertRaises(ValueError):e.evaluate(self.p,self.ref,self.b)
