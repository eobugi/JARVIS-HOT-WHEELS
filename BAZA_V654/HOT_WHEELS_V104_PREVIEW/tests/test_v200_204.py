import json,tempfile,unittest,subprocess,sys
from pathlib import Path
from copy import deepcopy
from jarvis_hw import rank_protocol_v200 as p, rank_capture_v201 as c, abstention_v202 as g, rank_metrics_v203 as m, rank_study_v204 as s
from jarvis_hw.study_seal_v196 import seal
from jarvis_hw.study_capture_v197 import capture
from jarvis_hw.workflow import digest
from jarvis_hw.transfer import encoded
from jarvis_hw.rank import Catalog
import test_v195_199 as support

class Base(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.path=Path(self.tmp.name)
        self.catalog=self.path/'catalog.csv';self.catalog.write_text('name,source,status,reason\nFord GT,fixture,eligible,\nFord GTX,fixture,eligible,\nPorsche 911,fixture,eligible,\nRare Racer,fixture,excluded,test\n')
        self.cat=Catalog(self.catalog)
        self.blob=support.photo(17);self.ref=support.ref(self.blob)
    def row(self,name='Ford GT',score=1.,**kwargs):
        r=dict(id='L1',box=[.1,.1,.3,.3],status='manual_review',candidates=[dict(name=name,score=score,evidence=[dict(text=name,ocr_confidence=.95,components=[])])],excluded_scope=[]);r.update(kwargs);return r
    def report(self,*rows):return dict(source_sha256=self.ref['source_sha256'],width=90,height=80,rows=list(rows))
    def cohort(self):
        protocol=p.freeze(self.catalog);anchor=digest(encoded(protocol));pairs=[(self.blob,self.ref),(support.photo(18),support.ref(support.photo(18)))];sealed=seal(protocol['ocr_plan'],protocol['ocr_anchor'],pairs);return protocol,anchor,pairs,sealed,digest(encoded(sealed))
    def captures(self,cohort,engine='vision'):
        protocol,_,pairs,sealed,sh=cohort;dirs=[]
        for i in range(len(pairs)):
            out=self.path/f'{engine}-{i}';capture(protocol['ocr_plan'],protocol['ocr_anchor'],sealed,sh,pairs,i,engine,out,confirm=True,fixture=support.fixture);dirs.append(out)
        return dirs

class V200(Base):
    def test_freeze(self):
        q=p.freeze(self.catalog);self.assertEqual(q['eligible_keys'],3);self.assertEqual(p.verify(q,digest(encoded(q)),self.catalog),q)
    def test_catalog_tamper(self):
        q=p.freeze(self.catalog);self.catalog.write_text(self.catalog.read_text()+'Honda Civic,fixture,eligible,\n')
        with self.assertRaises(ValueError):p.verify(q,digest(encoded(q)),self.catalog)
    def test_policy_tamper(self):
        q=p.freeze(self.catalog);q['policy']['minimum_score']=.1
        with self.assertRaises(ValueError):p.verify(q,digest(encoded(q)),self.catalog)
    def test_policy_list_detached(self):
        q=p.freeze(self.catalog);q['policy']['pipeline'].append('fake');self.assertNotIn('fake',p.POLICY['pipeline'])
        with self.assertRaises(ValueError):p.verify(q,digest(encoded(q)),self.catalog)
    def test_anchor(self):
        with self.assertRaises(ValueError):p.verify(p.freeze(self.catalog),'0'*64,self.catalog)
    def test_empty(self):
        self.catalog.write_text('name,source,status,reason\nRare Racer,fixture,excluded,test\n')
        with self.assertRaises(ValueError):p.freeze(self.catalog)

class V201(Base):
    def test_reference_free(self):
        lines=[dict(text='Ford GT',confidence=.95,box=[.1,.1,.2,.2],tile='whole')]
        _,reports=c.rank_lines(digest(self.blob),[90,80],lines,self.catalog)
        self.assertEqual(reports['baseline']['rows'][0]['candidates'][0]['name'],'Ford GT');self.assertEqual(reports['rescue']['source_sha256'],digest(self.blob))
    def test_empty_ocr(self):
        _,r=c.rank_lines(digest(self.blob),[90,80],[],self.catalog);self.assertFalse(r['baseline']['rows']);self.assertFalse(r['rescue']['rows'])
    def test_invalid_box(self):
        with self.assertRaises(ValueError):c.rank_lines(digest(self.blob),[90,80],[dict(text='Ford GT',confidence=.95,box=[0,0,2,1],tile='whole')],self.catalog)
    def test_capture_tamper(self):
        q=self.cohort();caps=self.captures(q);(caps[0]/'raw.bin').write_bytes(b'[]')
        with self.assertRaises(ValueError):c.replay_capture(q[3],q[4],0,'vision',caps[0],self.catalog)
    def test_capture_wrong_index(self):
        q=self.cohort();caps=self.captures(q)
        with self.assertRaises(ValueError):c.replay_capture(q[3],q[4],0,'vision',caps[1],self.catalog)

class V202(Base):
    def test_exact(self):
        d=g.decision(self.row());self.assertEqual(d['suggestion'],'Ford GT');self.assertTrue(d['review_required']);self.assertFalse(d['confirmed']);self.assertFalse(d['variant_confirmed'])
    def test_fuzzy(self):
        r=self.row();r['candidates'][0]['evidence'][0]['text']='Ford G7';self.assertIsNone(g.decision(r)['suggestion'])
    def test_join(self):
        r=self.row();r['candidates'][0]['evidence'][0]['components']=['A','B'];self.assertIsNone(g.decision(r)['suggestion'])
    def test_low_confidence(self):
        r=self.row();r['candidates'][0]['evidence'][0]['ocr_confidence']=.79;self.assertIsNone(g.decision(r)['suggestion'])
    def test_low_score(self):self.assertIsNone(g.decision(self.row(score=.89))['suggestion'])
    def test_weak_status(self):self.assertIsNone(g.decision(self.row(status='ambiguous'))['suggestion'])
    def test_competitors(self):
        for bucket in ('candidates','excluded_scope'):
            r=self.row();r[bucket].append(dict(name='Other',score=.93));self.assertIsNone(g.decision(r)['suggestion'])
    def test_margin_boundary(self):
        r=self.row();r['candidates'].append(dict(name='Other',score=.92));self.assertEqual(g.decision(r)['suggestion'],'Ford GT')

class V203(Base):
    def test_hit_and_unknown(self):
        t=m.measure(self.report(self.row()),self.ref,self.cat)['totals'];self.assertEqual((t['eligible_top1'],t['eligible_top3'],t['eligible_correct_suggestion'],t['unknown_labels']),(1,1,1,1));self.assertEqual(m.rates(t)['selective_accuracy'],1.)
    def test_wrong_suggestion(self):
        t=m.measure(self.report(self.row('Porsche 911')),self.ref,self.cat)['totals'];self.assertEqual(t['eligible_wrong_suggestion'],1);self.assertEqual(m.rates(t)['selective_accuracy'],0.)
    def test_no_candidate(self):
        t=m.measure(self.report(),self.ref,self.cat)['totals'];self.assertEqual(t['eligible_abstained'],1);self.assertIsNone(m.rates(t)['selective_accuracy'])
    def test_multiple_clusters(self):
        r=self.row();r2=self.row(id='L2');t=m.measure(self.report(r,r2),self.ref,self.cat)['totals'];self.assertEqual((t['ambiguous_labels'],t['eligible_top1'],t['ambiguous_region_suggested']),(1,0,2))
    def test_unknown_unmatched(self):
        t=m.measure(self.report(self.row(box=[.8,.8,1,1]),self.row(id='L2',box=[.72,.72,.76,.76])),self.ref,self.cat)['totals'];self.assertEqual((t['unknown_suggested'],t['unmatched_suggested']),(1,1))
    def test_out_of_catalog_and_excluded(self):
        for name,scope in [('Rare Racer','excluded'),('Absent car','out_of_catalog')]:
            ref=deepcopy(self.ref);ref['regions'][0]['expected']=name;t=m.measure(self.report(self.row()),ref,self.cat)['totals'];self.assertEqual(t[scope+'_suggested'],1);self.assertIsNone(m.rates(t)['top1'])
    def test_overlapping(self):
        ref=deepcopy(self.ref);ref['regions'].append(dict(id='C',box=[0,0,.7,.7],expected='Ford GT'));d=m.measure(self.report(self.row()),ref,self.cat);self.assertEqual(d['overlapping_reference_regions'],['L1']);self.assertEqual(d['totals']['eligible_abstained'],2)
    def test_overlap_with_single_match(self):
        ref=deepcopy(self.ref);ref['regions'].append(dict(id='C',box=[.5,.5,.75,.75],expected='Ford GT'));d=m.measure(self.report(self.row(),self.row(id='L2',box=[.5,.5,.6,.6])),ref,self.cat);self.assertEqual(d['totals']['eligible_top1'],0);self.assertEqual(d['totals']['ambiguous_region_suggested'],2)
    def test_geometry(self):
        r=self.report(self.row());r['height']=91
        with self.assertRaises(ValueError):m.measure(r,self.ref,self.cat)

class V204(Base):
    def evaluate(self,q,caps):return s.evaluate(q[0],q[1],self.catalog,q[3],q[4],q[2],'vision',caps)
    def test_integrated(self):
        q=self.cohort();result=self.evaluate(q,self.captures(q));self.assertEqual(result['kind'],'synthetic');self.assertEqual(result['mode'],'fixture');self.assertFalse(result['physical_recognition_measured']);self.assertEqual(result['totals']['baseline']['eligible_top1'],2)
    def test_incomplete(self):
        q=self.cohort()
        with self.assertRaises(ValueError):self.evaluate(q,[])
    def test_version_mix(self):
        q=self.cohort();caps=self.captures(q);path=caps[1]/'metadata.json';meta=json.loads(path.read_bytes());meta['engine_version']='other';path.write_bytes(encoded(meta))
        with self.assertRaises(ValueError):self.evaluate(q,caps)
    def test_cli_freeze(self):
        out=self.path/'protocol.json';cmd=[sys.executable,'-m','jarvis_hw.rank_study_v204','freeze','--catalog',str(self.catalog),'--out',str(out)];r=subprocess.run(cmd,capture_output=True,check=True,timeout=20);self.assertEqual(r.stdout.decode().strip(),digest(encoded(json.loads(out.read_bytes()))));self.assertNotEqual(subprocess.run(cmd,capture_output=True,timeout=20).returncode,0)
