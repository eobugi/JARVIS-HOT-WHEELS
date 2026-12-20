import unittest, tempfile, hashlib
from pathlib import Path
from dataclasses import replace
from PIL import Image,ImageEnhance
import HW_V709_HOLDOUT_EVAL_DRAFT as m
from TEST_HW_V709_LOCAL_MARKS_DRAFT import car,REG

class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
        self.a=self.sample('a','reference',car(),'A','M')
        self.b=self.sample('b','reference',car('stripe'),'B','M')
        self.q=self.sample('q','query',ImageEnhance.Brightness(car()).enhance(.85),'A','M')
        self.u=self.sample('u','query',car('blue'),'C','M','unknown')
        self.rows=[self.a,self.b,self.q,self.u]
    def sample(self,id,role,im,variant,model,condition='normal'):
        p=self.root/(id+'.png');im.save(p)
        return m.Sample(id,role,p.name,hashlib.sha256(p.read_bytes()).hexdigest(),id,model,variant,'body',condition)
    def test_prepare(self):
        a,b,images=m.prepare(self.root,self.rows);self.assertEqual((len(a),len(b),len(images)),(2,2,4))
    def test_leakage(self):
        with self.assertRaisesRegex(ValueError,'Source-group'):m.prepare(self.root,[self.a,self.b,replace(self.q,source_group='a')])
    def test_duplicate_pixels(self):
        p=self.root/'copy.bmp';Image.open(self.root/self.a.file).save(p)
        q=replace(self.q,file=p.name,sha256=hashlib.sha256(p.read_bytes()).hexdigest())
        with self.assertRaisesRegex(ValueError,'Duplicate'):m.prepare(self.root,[self.a,self.b,q])
    def test_duplicate_bytes(self):
        with self.assertRaisesRegex(ValueError,'Duplicate'):m.prepare(self.root,[self.a,self.b,replace(self.q,file=self.a.file,sha256=self.a.sha256)])
    def test_wrong_hash(self):
        with self.assertRaisesRegex(ValueError,'checksum'):m.prepare(self.root,[self.a,self.b,replace(self.q,sha256='0'*64)])
    def test_path_escape(self):
        with self.assertRaisesRegex(ValueError,'Unsafe'):m.prepare(self.root,[self.a,self.b,replace(self.q,file='../x')])
    def test_conflicting_model(self):
        with self.assertRaisesRegex(ValueError,'inconsistent'):m.prepare(self.root,[self.a,self.b,replace(self.q,model='Other')])
    def test_blind(self):
        def predict(image,medium,bank):
            self.assertIsInstance(image,Image.Image);self.assertEqual(medium,'body')
            self.assertEqual([(v,i) for v,i,_ in bank],[('A','ref0'),('B','ref1')])
            return dict(status='review_candidate',candidates=['A','B'])
        r=m.evaluate(self.root,self.rows,predict);self.assertEqual(r['overall']['variant_correct'],1)
        self.assertEqual(r['overall']['variant_precision'],.5);self.assertEqual(r['overall']['known_model_recall'],1.)
        self.assertEqual(r['overall']['unknown_variant_suggestion_rate'],1.)
        self.assertEqual(r['by_condition']['unknown']['n'],1)
        self.assertFalse(r['field_accuracy_certified'])
    def test_abstain(self):
        r=m.evaluate(self.root,self.rows,lambda *_:dict(status='ambiguous',candidates=['A']))
        self.assertEqual(r['overall']['coverage'],0.);self.assertIsNone(r['overall']['variant_precision'])
        self.assertEqual(r['overall']['known_top3_retrieval'],1.)
        self.assertEqual(r['overall']['known_variant_recall'],0.)
    def test_unknown_denominator(self):
        r=m.evaluate(self.root,self.rows[:3],lambda *_:dict(status='ambiguous',candidates=[]))
        self.assertIsNone(r['overall']['unknown_variant_suggestion_rate'])
    def test_out_of_bank(self):
        with self.assertRaisesRegex(ValueError,'candidate list'):m.evaluate(self.root,self.rows,lambda *_:dict(status='review_candidate',candidates=['C']))
    def test_no_candidate(self):
        with self.assertRaisesRegex(ValueError,'without candidate'):m.evaluate(self.root,self.rows,lambda *_:dict(status='review_candidate',candidates=[]))
    def test_duplicate_candidate(self):
        with self.assertRaisesRegex(ValueError,'candidate list'):m.evaluate(self.root,self.rows,lambda *_:dict(status='ambiguous',candidates=['A','A']))
    def test_same_medium(self):
        with self.assertRaisesRegex(ValueError,'same-medium'):m.evaluate(self.root,[self.a,replace(self.b,medium='package'),self.q],lambda *_:{})
    def test_real_part5_adapter_synthetic(self):
        r=m.evaluate(self.root,self.rows[:3],m.part5_predictor(REG))
        self.assertEqual(r['rows'][0]['top_variant'],'A')
        self.assertEqual(r['overall']['known_top3_retrieval'],1.)
        self.assertFalse(r['identity_confirmed'])
    def test_group_disjoint_multiple_references(self):
        r=m.prepare(self.root,[self.a,replace(self.b,source_group='a'),self.q]);self.assertEqual(len(r[0]),2)
    def test_symlink(self):
        (self.root/'link.png').symlink_to(self.root/self.q.file)
        with self.assertRaisesRegex(ValueError,'Symlink'):m.prepare(self.root,[self.a,self.b,replace(self.q,file='link.png')])

    def test_budget(self):
        from unittest.mock import patch
        with patch.object(m,'MAX_TOTAL_PIXELS',1):
            with self.assertRaisesRegex(ValueError,'budget'):m.prepare(self.root,self.rows)
    def test_unknown_model(self):
        r=m.evaluate(self.root,[self.a,self.b,self.q,replace(self.u,model='Other')],lambda *_:dict(status='review_candidate',candidates=['A']))
        self.assertEqual(r['overall']['unknown_model_suggestion_rate'],1.)
        self.assertEqual(r['overall']['model_precision'],.5)
        self.assertEqual(r['query_source_groups'],2)
    def test_cli_part5(self):
        import json,io
        from contextlib import redirect_stdout
        from dataclasses import asdict
        path=self.root/'manifest.json'
        path.write_text(json.dumps(dict(samples=[asdict(s) for s in self.rows[:3]],regions=[asdict(r) for r in REG])))
        f=io.StringIO()
        with redirect_stdout(f):m.main(['--root',str(self.root),'--manifest',str(path),'--engine','part5'])
        self.assertEqual(json.loads(f.getvalue())['rows'][0]['top_variant'],'A')
        
if __name__=='__main__':unittest.main()
