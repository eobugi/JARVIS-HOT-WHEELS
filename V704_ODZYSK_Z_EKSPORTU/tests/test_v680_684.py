import json,subprocess,sys,unittest
from unittest.mock import patch
from test_v670_674 import DatasetTests as Fixture
from jarvis_hw.dataset_v679 import execute
from jarvis_hw.dataset_v680 import ledger
from jarvis_hw.dataset_v681 import compatible
from jarvis_hw.dataset_v682 import transitions
from jarvis_hw.dataset_v684 import compare,read
from jarvis_hw.dataset_v673 import save
from jarvis_hw.evaluation_v668 import seal,verify

class ComparisonTests(unittest.TestCase):
    setUp=Fixture.setUp
    write=Fixture.write
    def completed(self, mode='correct'):
        def prediction(rows,*args):
            out=[]
            for r in rows:
                variant='A'; value=.9 if r['truth'] else .1
                if r['collection_id']=='hold':
                    if mode=='bad': variant='B'; value=.9
                    if mode=='withheld': value=.1
                out.append(dict(r,result=dict(candidates=[dict(variant=variant,combined=value)],quality_review_ready=True)))
            return out
        with patch('jarvis_hw.evaluation_v669.predict',side_effect=prediction):
            return execute(self.root,run=True)
    def alter(self, e, fn):
        r=e['report']; ex=r['experiment']['report']; fn(ex); r['experiment']=seal(ex); return seal(r)
    def test_ledger(self):
        r,ex,rows=ledger(self.completed()); self.assertEqual(len(rows),2); self.assertEqual(rows[0]['outcome'],'accepted_correct')
    def test_blocked(self): self.assertRaises(ValueError,ledger,execute(self.root))
    def test_wrong_identity(self):
        e=self.alter(self.completed(),lambda x:x['decision_ledger']['rows'][0].update(id='other')); self.assertRaises(ValueError,ledger,e)
    def test_wrong_score(self):
        e=self.alter(self.completed(),lambda x:x['decision_ledger']['rows'][0].update(score=.1)); self.assertRaises(ValueError,ledger,e)
    def test_wrong_outcome(self):
        e=self.alter(self.completed(),lambda x:x['decision_ledger']['rows'][0].update(outcome='wrong_known')); self.assertRaises(ValueError,ledger,e)
    def test_wrong_ratio(self):
        def bad(x):
            for m in (x['decision_ledger']['overall'],x['holdout']['overall']): m['precision']=.2
        self.assertRaises(ValueError,ledger,self.alter(self.completed(),bad))
    def test_wrong_reasons(self):
        e=self.alter(self.completed(),lambda x:x['decision_ledger']['rows'][1].update(reasons={'below_threshold':2})); self.assertRaises(ValueError,ledger,e)
    def test_dataset_mismatch(self):
        a=self.completed(); self.spec['thresholds']=[.7]; self.write(); self.assertRaisesRegex(ValueError,'dataset mismatch',compatible,a,self.completed())
    def test_protocol_mismatch(self):
        a=self.completed(); b=self.completed()
        def modify(x):
            s=x['trial_spec']['report']; s['policy']['min_accepted']=2; x['trial_spec']=seal(s)
        self.assertRaisesRegex(ValueError,'protocol mismatch',compatible,a,self.alter(b,modify))
    def test_regression(self):
        r=compare(self.completed(),self.completed('bad')); self.assertTrue(verify(r)); p=r['report']['paired']; self.assertEqual(p['new_wrong'],2); self.assertEqual(p['lost_correct'],1); self.assertEqual(p['matrix']['withheld']['wrong_unknown'],1)
    def test_recovery(self):
        p=compare(self.completed('bad'),self.completed())['report']['paired']; self.assertEqual(p['resolved_wrong'],2); self.assertEqual(p['gained_correct'],1)
    def test_same(self):
        a=self.completed(); r=compare(a,a)['report']; self.assertEqual(r['paired']['unchanged'],2); self.assertFalse(r['selection_allowed']); self.assertFalse(r['accuracy_verified'])
    def test_undefined_precision(self):
        r=compare(self.completed(),self.completed('withheld'))['report']; self.assertIsNone(r['changes']['ratios']['precision']['delta']); self.assertIsNone(r['changes']['ratios']['precision']['after'])
    def test_collection(self):
        r=compare(self.completed(),self.completed('bad'))['report']; self.assertEqual(r['changes']['collections'][0]['collection_id'],'hold'); self.assertEqual(r['changes']['collections'][0]['new_wrong'],2)
    def test_unpaired(self): self.assertRaises(ValueError,transitions,[{}],[])
    def test_duplicate_json(self):
        p=self.root/'dup.json'; p.write_text('{"x":1,"x":2}'); self.assertRaises(ValueError,read,p)
    def test_cli(self):
        a,b,c=[self.root/f'{k}.json' for k in ('old','new','comparison')]; save(self.completed(),a); save(self.completed('bad'),b)
        cmd=[sys.executable,'-B','-m','jarvis_hw.dataset_v684',str(a),str(b),'--output',str(c)]
        r=subprocess.run(cmd,capture_output=True,text=True,timeout=30); self.assertEqual(r.returncode,0,r.stderr); self.assertEqual(json.loads(r.stdout),json.loads(c.read_bytes()))
        old=c.read_bytes(); r=subprocess.run(cmd,capture_output=True,text=True,timeout=30); self.assertEqual(r.returncode,2); self.assertEqual(c.read_bytes(),old)
    def test_cli_bad_input(self):
        p=self.root/'bad.json'; p.write_text('{}'); r=subprocess.run([sys.executable,'-B','-m','jarvis_hw.dataset_v684',str(p),str(p)],capture_output=True,text=True,timeout=30); self.assertEqual(r.returncode,2)

del Fixture
