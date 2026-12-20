import io, unittest
from hashlib import sha256
from unittest.mock import patch
from PIL import Image
from test_v655_659 import photo,case
from jarvis_hw.evaluation_v660 import audit
from jarvis_hw.evaluation_v661 import support
from jarvis_hw.evaluation_v662 import freeze
from jarvis_hw.evaluation_v663 import by_collection
from jarvis_hw.evaluation_v664 import evaluate

class NewEvaluation(unittest.TestCase):
    def setUp(self):
        self.images={k:photo(i) for i,k in enumerate('abcd')}
        self.a=[case('a',self.images['a'],'cal', 'A'),case('b',self.images['b'],'cal',None)]
        self.b=[case('c',self.images['c'],'hold','A'),case('d',self.images['d'],'hold',None)]
        raw=photo(19); self.refs=[dict(image=raw,sha256=sha256(raw).hexdigest(),parent_sha256='1'*64,collection_id='refs',source='synthetic',variant='A',reviewed=True)]
        self.policy=dict(min_cases_per_class=1,min_collections_per_class=1)
    def rotated(self,raw):
        with Image.open(io.BytesIO(raw)) as im:
            out=io.BytesIO(); im.rotate(90,expand=True).save(out,'PNG'); return out.getvalue()
    def replace_query(self,key,raw,row):
        self.images[key]=raw; row['source_sha256']=sha256(raw).hexdigest()
    def test_ref_rotated(self):
        raw=self.rotated(self.images['a']); self.refs[0].update(image=raw,sha256=sha256(raw).hexdigest())
        r=audit(self.a,self.b,self.images,self.refs)
        self.assertTrue(any(x['left_id']=='a' and x['right_split']=='reference' and x['distance']==0 for x in r['near_matches']))
    def test_same_split_rotated(self):
        self.replace_query('b',self.rotated(self.images['a']),self.a[1]); r=audit(self.a,self.b,self.images,self.refs)
        self.assertTrue(any(x['left_id']=='a' and x['right_id']=='b' for x in r['near_matches']))
    def test_cross_split_rotated(self):
        self.replace_query('c',self.rotated(self.images['a']),self.b[0]); r=audit(self.a,self.b,self.images,self.refs)
        self.assertTrue(any(x['left_id']=='a' and x['right_id']=='c' for x in r['near_matches']))
    def test_budget(self):
        with self.assertRaisesRegex(ValueError,'comparison limit'): audit(self.a,self.b,self.images,self.refs,max_comparisons=100)
    def test_hash(self):
        with self.assertRaisesRegex(ValueError,'hash mismatch'): audit(self.a,self.b,dict(self.images,a=self.images['b']),self.refs)
    def test_clean_audit(self):
        r=audit(self.a,self.b,self.images,self.refs); self.assertFalse(r['review_required']); self.assertEqual(r['comparisons'],1440)
    def test_support(self):
        self.assertFalse(support(self.a,self.b)['ready']); self.assertTrue(support(self.a,self.b,**self.policy)['ready'])
    def test_missing_unknown(self):
        r=support(self.a,self.b[:1],**self.policy); self.assertIn('holdout:unknown:cases',r['issues'])
    def test_support_bool(self):
        with self.assertRaises(ValueError): support(self.a,self.b,min_cases_per_class=True)
    def test_fingerprint_stability(self):
        a=freeze(self.a,self.b,self.refs,iter([.9,.8,.9]),{}); b=freeze(self.a,self.b,self.refs,[.8,.9],{}); self.assertEqual(a['sha256'],b['sha256']); self.assertFalse(a['authenticated'])
    def test_fingerprint_label(self):
        a=freeze(self.a,self.b,self.refs,[.8],{}); self.b[0]['truth']=None; b=freeze(self.a,self.b,self.refs,[.8],{}); self.assertNotEqual(a['sha256'],b['sha256'])
    def test_fingerprint_policy(self):
        self.assertNotEqual(freeze(self.a,self.b,self.refs,[.8],{'p':1})['sha256'],freeze(self.a,self.b,self.refs,[.8],{'p':2})['sha256'])
    def test_grid_limit(self):
        with self.assertRaisesRegex(ValueError,'grid'): freeze(self.a,self.b,self.refs,[.8]*129,{})
    def prediction(self,rows,*args):
        return [dict(r,result=dict(candidates=[dict(variant='A',combined=.9 if r['truth'] else .1)],quality_review_ready=True)) for r in rows]
    def test_macro_missing(self):
        r=by_collection(self.prediction([dict(self.a[0],collection_id='x'),dict(self.a[1],collection_id='y')]),.8)
        self.assertEqual(r['macro']['precision'],dict(mean=1.,eligible_collections=1)); self.assertEqual(r['macro']['coverage']['mean'],.5)
    def test_macro_different_from_micro(self):
        r=by_collection(self.prediction([dict(self.a[0],id='1',collection_id='x'),dict(self.a[0],id='2',collection_id='x'),dict(self.a[1],id='3',collection_id='y')]),.8)
        self.assertAlmostEqual(r['overall']['coverage'],2/3); self.assertEqual(r['macro']['coverage']['mean'],.5)
    def test_overlap_blocks_scan(self):
        self.replace_query('b',self.rotated(self.images['a']),self.a[1]);
        with patch('jarvis_hw.evaluation_v664.predict') as p:
            self.assertEqual(evaluate(self.a,self.b,self.images,self.refs,[.8],**self.policy)['status'],'overlap_review_required'); p.assert_not_called()
    def test_support_blocks_scan(self):
        with patch('jarvis_hw.evaluation_v664.predict') as p:
            self.assertEqual(evaluate(self.a,self.b,self.images,self.refs,[.8])['status'],'insufficient_support'); p.assert_not_called()
    def test_frozen_threshold(self):
        with patch('jarvis_hw.evaluation_v664.predict',side_effect=self.prediction) as p:
            r=evaluate(self.a,self.b,self.images,self.refs,iter([.8,.85]),**self.policy); self.assertEqual(p.call_count,2); self.assertEqual(r['holdout']['overall']['threshold'],.85); self.assertEqual(r['holdout']['overall']['accepted_correct'],1); self.assertFalse(r['production_change'])
    def test_no_threshold(self):
        with patch('jarvis_hw.evaluation_v664.predict',return_value=[dict(r,result={}) for r in self.a]) as p:
            r=evaluate(self.a,self.b,self.images,self.refs,[.8],**self.policy); self.assertEqual(r['status'],'no_threshold'); self.assertEqual(p.call_count,1); self.assertIsNone(r['holdout'])
    def test_actual_scan(self):
        r=evaluate(self.a,self.b,self.images,self.refs,[.8],**self.policy); self.assertIn(r['status'],('no_threshold','experiment_completed')); self.assertIsNotNone(r['calibration']); self.assertFalse(r['accuracy_verified'])
