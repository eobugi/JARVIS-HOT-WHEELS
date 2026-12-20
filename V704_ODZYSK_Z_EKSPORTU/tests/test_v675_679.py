import json,tempfile,unittest,subprocess,sys
from pathlib import Path
from unittest.mock import patch
from test_v670_674 import DatasetTests as Fixture
from jarvis_hw.dataset_v672 import load
from jarvis_hw.dataset_v675 import coverage
from jarvis_hw.dataset_v676 import fingerprint
from jarvis_hw.dataset_v677 import checked
from jarvis_hw.dataset_v678 import summarize
from jarvis_hw.dataset_v679 import execute,inspect_file
from jarvis_hw.dataset_v673 import save
from jarvis_hw.evaluation_v668 import seal

# Reuse fixture methods, not its tests.
class OperatorTests(unittest.TestCase):
    setUp=Fixture.setUp
    write=Fixture.write
    def test_coverage(self):
        c=coverage(load(self.root)); self.assertTrue(c['complete_declared_coverage']); self.assertEqual(c['unknown'],dict(calibration=1,holdout=1)); self.assertFalse(c['labels_verified'])
    def test_unreviewed(self):
        self.spec['references'][0]['reviewed']=False; self.write(); c=coverage(load(self.root)); self.assertEqual(c['variants'][0]['missing'],['reviewed_references'])
    def test_missing_variant(self):
        d=load(self.root); d['refs'].append(dict(d['refs'][0],variant='B')); self.assertEqual(coverage(d)['variants'][1]['missing'],['calibration','holdout'])
    def test_fingerprint(self):
        p=self.root/'a.py'; p.write_text('a=1'); before=fingerprint(self.root); self.assertEqual(before,fingerprint(self.root)); p.write_text('a=2'); self.assertNotEqual(before['source_sha256'],fingerprint(self.root)['source_sha256'])
    def test_fingerprint_empty(self):
        with self.assertRaises(ValueError): fingerprint(self.root/'images')
    def test_fingerprint_symlink(self):
        (self.root/'a.py').symlink_to(self.root/'dataset.json'); self.assertRaises(ValueError,fingerprint,self.root)
    def test_preflight(self):
        with patch('jarvis_hw.dataset_v679.evaluate') as ev:
            r=execute(self.root); ev.assert_not_called(); self.assertEqual(checked(r)['status'],'preflight_only'); self.assertIsNone(summarize(r)['holdout'])
    def test_block(self):
        self.spec['policy']['min_cases_per_class']=2; self.write()
        with patch('jarvis_hw.dataset_v679.evaluate') as ev:
            r=execute(self.root,run=True); ev.assert_not_called(); self.assertEqual(summarize(r)['status'],'blocked')
    def test_actual(self):
        r=execute(self.root,run=True); self.assertEqual(checked(r)['status'],'experiment_reported'); self.assertIn(summarize(r)['experiment_status'],('no_threshold','experiment_completed'))
    def completed(self):
        def prediction(rows,*args):
            return [dict(r,result=dict(candidates=[dict(variant='A',combined=.9 if r['truth'] else .1)],quality_review_ready=True)) for r in rows]
        with patch('jarvis_hw.evaluation_v669.predict',side_effect=prediction): return execute(self.root,run=True)
    def test_completed(self):
        r=self.completed(); self.assertEqual(summarize(r)['holdout']['accepted_correct'],1); self.assertEqual(summarize(r)['holdout']['withheld'],1)
    def test_tamper_outer(self):
        r=execute(self.root); r['report']['production_change']=True; self.assertRaises(ValueError,checked,r)
    def test_tamper_inner_reseal_outer(self):
        r=execute(self.root)['report']; r['preflight']['report']['ready']=False; self.assertRaises(ValueError,checked,seal(r))
    def test_bad_manifest_link(self):
        r=execute(self.root)['report']; r['manifest_sha256']='0'*64; self.assertRaises(ValueError,checked,seal(r))
    def test_bad_threshold_link(self):
        r=self.completed()['report']; ex=r['experiment']['report']; ex['decision_ledger']['threshold']=.2; r['experiment']=seal(ex); self.assertRaises(ValueError,checked,seal(r))
    def test_source_change(self):
        with patch('jarvis_hw.dataset_v679.fingerprint',side_effect=[{'a':1},{'a':2}]): self.assertRaisesRegex(ValueError,'changed',execute,self.root)
    def test_file_roundtrip(self):
        p=self.root/'result.json'; r=execute(self.root); save(r,p); self.assertEqual(inspect_file(p),summarize(r))
    def test_duplicate_json(self):
        p=self.root/'result.json'; p.write_text('{"report":1,"report":2}'); self.assertRaises(ValueError,inspect_file,p)
    def test_cli(self):
        p=self.root/'cli.json'; base=[sys.executable,'-B','-m','jarvis_hw.dataset_v679']; a=subprocess.run(base+['evaluate',str(self.root),'--output',str(p)],capture_output=True,text=True,timeout=30); self.assertEqual(a.returncode,0,a.stderr)
        b=subprocess.run(base+['inspect',str(p)],capture_output=True,text=True,timeout=30); self.assertEqual(b.returncode,0,b.stderr); self.assertEqual(json.loads(a.stdout),json.loads(b.stdout))
        c=subprocess.run(base+['evaluate',str(self.root),'--output',str(p)],capture_output=True,text=True,timeout=30); self.assertEqual(c.returncode,2)
# unittest discovery must not collect the imported fixture class twice.
del Fixture
