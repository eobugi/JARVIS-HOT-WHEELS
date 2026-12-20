import unittest,io,copy
from hashlib import sha256
from unittest.mock import patch
from PIL import Image
from test_v655_659 import photo,case
from jarvis_hw.evaluation_v665 import audit_references
from jarvis_hw.evaluation_v666 import decisions
from jarvis_hw.evaluation_v667 import sensitivity
from jarvis_hw.evaluation_v668 import seal,verify
from jarvis_hw.evaluation_v669 import evaluate

class ReviewTests(unittest.TestCase):
    def setUp(self):
        self.images={k:photo(i) for i,k in enumerate('abcd')}
        self.a=[case('a',self.images['a'],'cal','A'),case('b',self.images['b'],'cal',None)]
        self.b=[case('c',self.images['c'],'hold','A'),case('d',self.images['d'],'hold2',None)]
        self.ref=self.reference(photo(19)); self.refs=[self.ref]
        self.policy=dict(min_cases_per_class=1,min_collections_per_class=1)
    def reference(self,raw,**kw):
        return dict(dict(image=raw,sha256=sha256(raw).hexdigest(),parent_sha256='1'*64,collection_id='refs',source='synthetic',variant='A',reviewed=True),**kw)
    def prediction(self,rows,*args):
        return [dict(r,result=dict(candidates=[dict(variant='A',combined=.9 if r['truth'] else .1)],quality_review_ready=True)) for r in rows]
    def test_exact_conflict(self):
        r=audit_references([self.ref,dict(self.ref,variant='B')]); self.assertTrue(r['review_required']); self.assertTrue(r['conflicts'][0]['exact'])
    def test_same_variant_same_group(self):
        r=audit_references([self.ref,self.ref]); self.assertFalse(r['review_required']); self.assertEqual(len(r['matches']),1)
    def test_rotated_conflict(self):
        with Image.open(io.BytesIO(self.ref['image'])) as im:
            b=io.BytesIO(); im.rotate(90,expand=True).save(b,'PNG')
        r=audit_references([self.ref,self.reference(b.getvalue(),variant='B')]); self.assertEqual(r['conflicts'][0]['distance'],0); self.assertFalse(r['conflicts'][0]['exact'])
    def test_parent_conflict(self):
        r=audit_references([self.ref,self.reference(photo(20),collection_id='other')]); self.assertEqual(r['conflicting_parent_count'],1)
    def test_hash_invalid(self):
        with self.assertRaisesRegex(ValueError,'hash mismatch'): audit_references([dict(self.ref,sha256='0'*64)])
    def test_budget(self):
        with self.assertRaises(ValueError): audit_references([self.ref,self.ref],max_comparisons=100)
    def test_decisions_match_totals(self):
        rows=self.prediction(self.a+self.b); rows[1]['result']['candidates'][0]['combined']=.9; rows[2]['result']['candidates'][0]['variant']='B'
        d=decisions(rows,.8); self.assertEqual([r['outcome'] for r in d['rows']],['accepted_correct','wrong_unknown','wrong_known','withheld']); self.assertEqual(sum(d['overall'][k] for k in ('accepted_correct','wrong_known','wrong_unknown','withheld')),4)
    def test_invalid_score_redacted(self):
        rows=self.prediction(self.a); rows[0]['result']['candidates'][0]['combined']=float('nan'); self.assertIsNone(decisions(rows,.8)['rows'][0]['score'])
    def test_sensitivity(self):
        r=sensitivity(self.prediction(self.b),.8); self.assertEqual(r['ranges']['coverage'],dict(minimum=0.,maximum=1.,eligible=2)); self.assertEqual(r['ranges']['precision']['eligible'],1)
    def test_single_collection(self):
        r=sensitivity(self.prediction(self.a),.8); self.assertEqual(r['rows'],[]); self.assertIsNone(r['ranges']['precision']['minimum'])
    def test_checksum(self):
        source={'a':[1],'b':'ż'}; e=seal(source); source['a'].append(2); self.assertTrue(verify(e)); self.assertEqual(e['report']['a'],[1]); e['report']['a'].append(3); self.assertFalse(verify(e))
    def test_canonical(self): self.assertEqual(seal({'b':2,'a':1})['sha256'],seal({'a':1,'b':2})['sha256'])
    def test_bad_envelope(self): self.assertFalse(verify({})); self.assertFalse(verify(dict(seal({}),authenticated=True)))
    def test_reference_gate(self):
        with patch('jarvis_hw.evaluation_v669.predict') as p:
            r=evaluate(self.a,self.b,self.images,[self.ref,dict(self.ref,variant='B')],[.8],**self.policy); p.assert_not_called(); self.assertEqual(r['report']['status'],'reference_review_required'); self.assertTrue(verify(r))
    def test_combined_budget(self):
        with self.assertRaisesRegex(ValueError,'combined comparison'): evaluate(self.a,self.b,self.images,[self.ref,self.reference(photo(20))],[.8],max_comparisons=2100,**self.policy)
    def test_completed(self):
        with patch('jarvis_hw.evaluation_v669.predict',side_effect=self.prediction) as p:
            e=evaluate(self.a,self.b,self.images,self.refs,[.8,.85],**self.policy); self.assertEqual(p.call_count,2)
        r=e['report']; self.assertTrue(verify(e)); self.assertTrue(verify(r['trial_spec'])); self.assertEqual(r['status'],'experiment_completed'); self.assertEqual(r['decision_ledger']['threshold'],.85); self.assertFalse(r['accuracy_verified'] or r['production_change']); self.assertEqual(r['holdout']['overall'],r['decision_ledger']['overall'])
    def test_no_threshold(self):
        with patch('jarvis_hw.evaluation_v669.predict',return_value=[dict(r,result={}) for r in self.a]) as p:
            r=evaluate(self.a,self.b,self.images,self.refs,[.8],**self.policy)['report']; self.assertEqual(p.call_count,1); self.assertIsNone(r['decision_ledger'])
    def test_actual_scan(self):
        e=evaluate(self.a,self.b,self.images,self.refs,[.8],**self.policy); self.assertTrue(verify(e)); self.assertIn(e['report']['status'],('no_threshold','experiment_completed')); self.assertIsNotNone(e['report']['calibration'])
