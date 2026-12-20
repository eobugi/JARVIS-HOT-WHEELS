import copy,json,subprocess,sys,unittest
from hashlib import sha256
from unittest.mock import patch
from test_v680_684 import ComparisonTests as Fixture
from test_v655_659 import photo
from jarvis_hw.dataset_v684 import compare
from jarvis_hw.dataset_v690 import confusion
from jarvis_hw.dataset_v691 import priorities
from jarvis_hw.dataset_v692 import prepare,decisions
from jarvis_hw.dataset_v693 import stage
from jarvis_hw.evaluation_v668 import verify

class IntakeTests(unittest.TestCase):
    setUp=Fixture.setUp
    write=Fixture.write
    completed=Fixture.completed
    def candidate(self):
        raw=photo(28); (self.root/'images/new.png').write_bytes(raw)
        return dict(id='new',file='images/new.png',sha256=sha256(raw).hexdigest(),collection_id='new-collection',source='manual synthetic',suggested_variant='A')
    def queue(self,c): return prepare(self.root,self.spec,sha256((self.root/'dataset.json').read_bytes()).hexdigest(),c)
    def answers(self,q):
        r=q['report']['candidates'][0]
        return dict(queue_sha256=q['sha256'],decisions=[dict(id=r['id'],sha256=r['sha256'],decision='accept',variant='B',reviewer='tester',evidence='synthetic known label',single_object=True)])
    def test_confusion(self):
        a,b=self.completed(),self.completed('bad'); r=confusion(a,b,compare(a,b)); self.assertTrue(verify(r)); self.assertEqual(sum(p['count'] for p in r['report']['confusion_pairs']),2); self.assertFalse(r['report']['holdout_tuning_allowed'])
    def test_priorities(self): self.assertEqual([r['variant'] for r in priorities(self.spec,['A','B'])],['B','A'])
    def test_priorities_ignore_holdout(self):
        old=priorities(self.spec,['A','B']); self.spec['holdout'][0]['truth']='B'; self.assertEqual(priorities(self.spec,['A','B']),old)
    def test_duplicate_catalog(self): self.assertRaises(ValueError,priorities,self.spec,['A','A'])
    def test_prepare(self): self.assertTrue(verify(self.queue([self.candidate()])))
    def test_reserved_group(self):
        c=self.candidate(); c['collection_id']='hold'; self.assertRaisesRegex(ValueError,'reserved',self.queue,[c])
    def test_reserved_hash(self):
        c=self.candidate(); c['sha256']=self.spec['holdout'][0]['source_sha256']; self.assertRaisesRegex(ValueError,'reserved',self.queue,[c])
    def test_duplicate(self):
        c=self.candidate(); self.assertRaises(ValueError,self.queue,[c,c])
    def test_tampered_photo(self):
        c=self.candidate(); (self.root/c['file']).write_bytes(photo(29)); self.assertRaisesRegex(ValueError,'hash',self.queue,[c])
    def test_label_confirmation(self):
        q=self.queue([self.candidate()]); r=decisions(q,self.answers(q))[0]; self.assertEqual(r['variant'],'B'); self.assertEqual(r['parent_sha256'],r['sha256'])
    def test_no_evidence(self):
        q=self.queue([self.candidate()]); a=self.answers(q); a['decisions'][0]['evidence']=''; self.assertRaises(ValueError,decisions,q,a)
    def test_not_single(self):
        q=self.queue([self.candidate()]); a=self.answers(q); a['decisions'][0]['single_object']=False; self.assertRaises(ValueError,decisions,q,a)
    def test_missing_answer(self):
        q=self.queue([self.candidate()]); a=self.answers(q); a['decisions']=[]; self.assertRaises(ValueError,decisions,q,a)
    def test_wrong_queue(self):
        q=self.queue([self.candidate()]); a=self.answers(q); a['queue_sha256']='0'*64; self.assertRaises(ValueError,decisions,q,a)
    def test_defer(self):
        q=self.queue([self.candidate()]); a=self.answers(q); a['decisions'][0].update(decision='defer',variant=None); self.assertEqual(decisions(q,a),[])
    def test_stage(self):
        c=[self.candidate()]; q=self.queue(c); old=(self.root/'dataset.json').read_bytes(); r=stage(self.root,'dataset.json',c,self.answers(q)); self.assertTrue(verify(r)); self.assertEqual(r['report']['status'],'staged_for_manual_import'); self.assertEqual(r['report']['candidate_references'][0]['variant'],'B'); self.assertEqual((self.root/'dataset.json').read_bytes(),old); self.assertTrue(r['report']['new_independent_holdout_required'])
    def test_overlap_blocked(self):
        c=[self.candidate()]; q=self.queue(c)
        with patch('jarvis_hw.dataset_v693.audit',return_value={'review_required':True}): r=stage(self.root,'dataset.json',c,self.answers(q))['report']
        self.assertEqual(r['status'],'blocked'); self.assertEqual(r['candidate_references'],[])
    def test_manifest_changed(self):
        c=[self.candidate()]; q=self.queue(c); self.spec['thresholds']=[.7]; self.write(); self.assertRaises(ValueError,stage,self.root,'dataset.json',c,self.answers(q))
    def test_cli(self):
        c=[self.candidate()]; q=self.queue(c); a=self.answers(q); cp=self.root/'c.json'; ap=self.root/'a.json'; out=self.root/'out.json'; cp.write_text(json.dumps(c)); ap.write_text(json.dumps(a)); cmd=[sys.executable,'-B','-m','jarvis_hw.dataset_v694','stage',str(self.root),str(cp),str(ap),'--output',str(out)]
        r=subprocess.run(cmd,capture_output=True,text=True,timeout=30); self.assertEqual(r.returncode,0,r.stderr); self.assertTrue(verify(json.loads(out.read_bytes()))); old=out.read_bytes(); r=subprocess.run(cmd,capture_output=True,text=True,timeout=30); self.assertEqual(r.returncode,2); self.assertEqual(old,out.read_bytes())

del Fixture
