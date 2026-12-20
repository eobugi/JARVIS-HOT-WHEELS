import json,subprocess,sys,unittest,copy
from test_v680_684 import ComparisonTests as Fixture
from jarvis_hw.dataset_v684 import compare
from jarvis_hw.dataset_v685 import replay
from jarvis_hw.dataset_v686 import inventory,differences
from jarvis_hw.dataset_v676 import fingerprint
from jarvis_hw.dataset_v689 import audit
from jarvis_hw.dataset_v673 import save
from jarvis_hw.evaluation_v668 import seal,verify

class AuditTests(unittest.TestCase):
    setUp=Fixture.setUp
    write=Fixture.write
    completed=Fixture.completed
    def pair(self,mode='bad'):
        a,b=self.completed(),self.completed(mode); return a,b,compare(a,b)
    def test_replay(self):
        a,b,c=self.pair(); self.assertEqual(replay(a,b,c),c)
    def test_checksum(self):
        a,b,c=self.pair(); c['report']['paired']['new_wrong']=0; self.assertRaisesRegex(ValueError,'checksum',replay,a,b,c)
    def test_resealed_fabrication(self):
        a,b,c=self.pair(); c['report']['paired']['new_wrong']=0; self.assertRaisesRegex(ValueError,'replay',replay,a,b,seal(c['report']))
    def test_reversed_inputs(self):
        a,b,c=self.pair(); self.assertRaises(ValueError,replay,b,a,c)
    def test_inventory(self):
        r=fingerprint(); self.assertEqual(len(inventory(r)),r['source_files'])
    def test_inventory_tamper(self):
        r=fingerprint(); r['files'][0]['bytes']+=1; self.assertRaises(ValueError,inventory,r)
    def test_inventory_duplicate(self):
        r=fingerprint(); r['files'].append(r['files'][0]); r['source_files']+=1; self.assertRaises(ValueError,inventory,r)
    def test_inventory_path(self):
        r=fingerprint(); r['files'][0]['name']='../escape.py'; self.assertRaises(ValueError,inventory,r)
    def test_inventory_bool_size(self):
        r=fingerprint(); r['files'][0]['bytes']=True; self.assertRaises(ValueError,inventory,r)
    def test_source_diff(self):
        a=self.root/'src_a'; b=self.root/'src_b'; a.mkdir(); b.mkdir()
        for p,t in [(a/'a.py','a'),(b/'a.py','b'),(a/'old.py','x'),(b/'new.py','y')]: p.write_text(t)
        r=differences(fingerprint(a),fingerprint(b)); self.assertEqual((r['added'],r['removed'],r['changed']),(['new.py'],['old.py'],['a.py']))
    def test_env_diff(self):
        a=fingerprint(); b=copy.deepcopy(a); b['python']='other'; self.assertEqual(differences(a,b)['environment']['python']['after'],'other')
    def test_review_wrong(self):
        r=audit(*self.pair())['report']; self.assertEqual(r['summary']['flags']['current_wrong'],2); self.assertEqual(r['summary']['flags']['lost_correct'],1); self.assertEqual(r['summary']['review_cases'],2)
    def test_review_withheld(self):
        r=audit(*self.pair('withheld'))['report']; self.assertEqual(r['summary']['flags']['current_withheld'],2); self.assertEqual(r['summary']['flags']['lost_correct'],1)
    def test_unchanged_withheld(self):
        a=self.completed(); r=audit(a,a,compare(a,a))['report']; self.assertEqual(r['summary']['review_cases'],1); self.assertEqual(r['summary']['not_flagged'],1)
    def test_flags(self):
        r=audit(*self.pair()); self.assertTrue(verify(r)); self.assertFalse(r['report']['selection_allowed']); self.assertFalse(r['report']['accuracy_verified']); self.assertFalse(r['report']['summary']['holdout_tuning_allowed'])
    def test_cli_no_clobber(self):
        paths=[self.root/f'audit_{i}.json' for i in range(4)]
        for e,p in zip(self.pair(),paths): save(e,p)
        cmd=[sys.executable,'-B','-m','jarvis_hw.dataset_v689',*map(str,paths[:3]),'--output',str(paths[3])]
        r=subprocess.run(cmd,capture_output=True,text=True,timeout=30); self.assertEqual(r.returncode,0,r.stderr); self.assertEqual(json.loads(r.stdout),json.loads(paths[3].read_bytes())); old=paths[3].read_bytes()
        r=subprocess.run(cmd,capture_output=True,text=True,timeout=30); self.assertEqual(r.returncode,2); self.assertEqual(paths[3].read_bytes(),old)
    def test_cli_reject(self):
        p=self.root/'bad.json'; p.write_text('{}'); r=subprocess.run([sys.executable,'-B','-m','jarvis_hw.dataset_v689',str(p),str(p),str(p)],capture_output=True,text=True,timeout=30); self.assertEqual(r.returncode,2)

del Fixture
