import io, unittest, warnings
from hashlib import sha256
from unittest.mock import patch
from PIL import Image
from jarvis_hw.calibration_v605 import fingerprint
from jarvis_hw.evaluation_v656 import prepare
from jarvis_hw.evaluation_v657 import labels
from jarvis_hw.evaluation_v658 import predict
from jarvis_hw.evaluation_v659 import evaluate


def photo(seed):
    import random
    rng=random.Random(seed)
    im=Image.new('L',(90,80)); im.putdata([rng.randrange(256) for _ in range(7200)])
    b=io.BytesIO(); im.save(b,'PNG'); return b.getvalue()


def case(id,raw,group,truth='A'):
    return dict(id=id,source_sha256=sha256(raw).hexdigest(),collection_id=group,truth=truth,label_reviewed=True,single_object=True)


class EvaluationTests(unittest.TestCase):
    def setUp(self):
        self.images={k:photo(i) for i,k in enumerate('abcd')}
        self.a=[case('a',self.images['a'],'cal'),case('b',self.images['b'],'cal',None)]
        self.b=[case('c',self.images['c'],'hold'),case('d',self.images['d'],'hold',None)]
        raw=photo(19); self.refs=[dict(image=raw,sha256=sha256(raw).hexdigest(),parent_sha256='1'*64,collection_id='refs',source='synthetic',variant='A',reviewed=True)]
    def test_pillow_no_warning_and_same_bits(self):
        raw=self.images['a']
        with Image.open(io.BytesIO(raw)) as im:
            gray=im.convert('L').resize((9,8))
            expected=sum((gray.getpixel((x,y))>gray.getpixel((x+1,y)))<<(y*8+x) for y in range(8) for x in range(8))
        with warnings.catch_warnings():
            warnings.simplefilter('error',DeprecationWarning)
            self.assertEqual(fingerprint(raw),(sha256(raw).hexdigest(),expected))
    def test_prepare(self): self.assertEqual(len(prepare(self.a,self.b,self.images,self.refs)[0]),2)
    def test_duplicate_inside_split(self):
        self.a[1]['source_sha256']=self.a[0]['source_sha256']
        with self.assertRaisesRegex(ValueError,'duplicate source'): prepare(self.a,self.b,self.images,self.refs)
    def test_reference_group_overlap(self):
        self.refs[0]['collection_id']='cal'
        with self.assertRaisesRegex(ValueError,'overlap'): prepare(self.a,self.b,self.images,self.refs)
    def test_reference_parent_overlap(self):
        self.refs[0]['parent_sha256']=self.a[0]['source_sha256']
        with self.assertRaisesRegex(ValueError,'overlap'): prepare(self.a,self.b,self.images,self.refs)
    def test_query_hash(self):
        self.images['a']=self.images['b']
        with self.assertRaisesRegex(ValueError,'hash mismatch'): prepare(self.a,self.b,self.images,self.refs)
    def test_label_review(self):
        self.a[0]['label_reviewed']=False
        with self.assertRaises(ValueError): labels(self.a,self.refs)
    def test_label_unknown(self):
        self.a[0]['truth']='not in bank'
        with self.assertRaises(ValueError): labels(self.a,self.refs)
    def test_no_precomputed(self):
        self.a[0]['result']={}
        with self.assertRaises(ValueError): labels(self.a,self.refs)
    def test_real_scan(self):
        # Actual V654 call; deliberately empty bank exercises abstention, not recognition.
        r=predict(self.a[:1],self.images,[])[0]
        self.assertEqual(r['prediction_status'],'no_region'); self.assertFalse(r['result']['quality_review_ready'])
    def test_multiple_regions(self):
        with patch('jarvis_hw.evaluation_v658.scan',return_value=dict(photo=self.a[0]['source_sha256'],rows=[{},{}])):
            r=predict(self.a[:1],self.images,self.refs)[0]
        self.assertEqual(r['prediction_status'],'ambiguous_regions'); self.assertFalse(r['result']['confirmed'])
    def test_source_mismatch(self):
        with patch('jarvis_hw.evaluation_v658.scan',return_value={'photo':'wrong'}):
            with self.assertRaisesRegex(ValueError,'source mismatch'): predict(self.a[:1],self.images,self.refs)
    def test_leakage_blocks_scanning(self):
        with patch('jarvis_hw.evaluation_v659.audit_transforms',return_value={'review_required':True}),patch('jarvis_hw.evaluation_v659.predict') as p:
            out=evaluate(self.a,self.b,self.images,self.refs,[.8]); p.assert_not_called(); self.assertIsNone(out['trial'])
    def test_no_threshold_no_holdout(self):
        with patch('jarvis_hw.evaluation_v659.audit_transforms',return_value={'review_required':False}),patch('jarvis_hw.evaluation_v659.predict',return_value=[dict(r,result={}) for r in self.a]) as p:
            out=evaluate(self.a,self.b,self.images,self.refs,[.8]); self.assertEqual(p.call_count,1); self.assertIsNone(out['predictions']['holdout'])
    def test_frozen_threshold(self):
        def prediction(rows,*args):
            return [dict(r,result=dict(candidates=[dict(variant='A',combined=.9 if r['truth'] else .1)],quality_review_ready=True)) for r in rows]
        with patch('jarvis_hw.evaluation_v659.audit_transforms',return_value={'review_required':False}),patch('jarvis_hw.evaluation_v659.predict',side_effect=prediction) as p:
            out=evaluate(self.a,self.b,self.images,self.refs,iter([.8,.85])); self.assertEqual(p.call_count,2)
        self.assertEqual(out['trial']['holdout']['threshold'],.85); self.assertEqual(out['trial']['holdout']['accepted_correct'],1); self.assertFalse(out['calibrated'] or out['production_change'])

    def test_missing_reference_source(self):
        del self.refs[0]['source']
        with self.assertRaisesRegex(ValueError,'missing reference source'): prepare(self.a,self.b,self.images,self.refs)
    def test_actual_nonempty_pipeline(self):
        out=evaluate(self.a,self.b,self.images,self.refs,[.8])
        self.assertFalse(out['audit']['review_required'])
        self.assertEqual(len(out['predictions']['calibration']),2)
        self.assertFalse(out['accuracy_verified'])
