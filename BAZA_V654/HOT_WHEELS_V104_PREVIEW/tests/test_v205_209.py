import json,os,sqlite3,tempfile,unittest,zipfile,subprocess,sys
from pathlib import Path
from contextlib import closing
from unittest.mock import patch
from jarvis_hw import legacy_triage_v205 as t,legacy_inventory_v206 as i,legacy_recovery_v207 as r,m1_evidence_v208 as e,recovery_desk_v209 as d
BASE=Path(__file__).resolve().parents[1]
class Triage(unittest.TestCase):
    def setUp(self):self.raw=(BASE/'checkpoints/V204_LEGACY_REGRESSION.txt').read_bytes()
    def test_real(self):
        x=t.triage(self.raw);self.assertEqual((x['total'],x['passed'],x['missing_image_errors'],x['unresolved']),(647,543,99,5));self.assertFalse(x['all_passed'])
    def test_truncated(self):
        with self.assertRaises(ValueError):t.triage(self.raw[:-50])
    def test_duplicate(self):
        with self.assertRaises(ValueError):t.triage(self.raw.splitlines()[0]+b'\n'+self.raw)
    def test_count(self):
        with self.assertRaises(ValueError):t.triage(self.raw.replace(b'Ran 647 tests',b'Ran 648 tests'))
    def test_traceback(self):
        with self.assertRaises(ValueError):t.triage(self.raw.replace(b'ERROR: test_',b'ERROR: changed_',1))
class Fixture(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.base=Path(self.tmp.name);self.root=self.base/'source';self.root.mkdir();self.legacy=self.root/'legacy';self.legacy.mkdir();self.data=b'original bytes';self.h=i.digest(self.data);self.name='examples/photo.webp';(self.legacy/'RELEASE.sha256').write_text(self.h+'  '+self.name+'\n');(self.root/'candidate').write_bytes(self.data);(self.root/'MANIFEST.sha256').write_text(self.h+'  candidate\n')
    def locate(self):return i.locate(i.audit(self.legacy),self.root)
class Inventory(Fixture):
    def test_missing(self):self.assertEqual(i.audit(self.legacy)['rows'][0]['state'],'missing')
    def test_matching(self):
        p=self.legacy/self.name;p.parent.mkdir();p.write_bytes(self.data);self.assertTrue(i.audit(self.legacy)['complete'])
    def test_different(self):
        p=self.legacy/self.name;p.parent.mkdir();p.write_bytes(b'wrong');self.assertEqual(i.audit(self.legacy)['rows'][0]['state'],'different')
    def test_exact(self):self.assertEqual(self.locate()['matches'][self.h],[dict(file='candidate',member=None)])
    def test_wrong_bytes(self):
        (self.root/'candidate').write_bytes(b'wrong');self.assertEqual(self.locate()['matches'][self.h],[])
    def test_zip(self):
        with zipfile.ZipFile(self.root/'a.zip','w') as z:z.writestr('other/name',self.data)
        loc=i.locate(i.audit(self.legacy),self.root,archives=['a.zip']);self.assertEqual(len(loc['matches'][self.h]),2)
    def test_inbox(self):
        inbox=self.base/'inbox';inbox.mkdir();(inbox/'renamed').write_bytes(self.data);(inbox/'same_name_wrong').write_bytes(b'wrong');(inbox/'link').symlink_to(inbox/'renamed');loc=i.locate_inbox(i.audit(self.legacy),inbox);self.assertEqual(loc['matches'][self.h],[dict(file='renamed',member=None)]);self.assertIn('link',loc['skipped'])
        dest=self.base/'staged';out=r.stage(self.legacy,inbox,dest,r.plan(self.legacy,loc));self.assertEqual(out['staged'],[self.name])
    def test_traversal(self):
        for name in ('../bad','/abs','a//b','a\\b'):
            with self.assertRaises(ValueError):i.manifest((self.h+'  '+name).encode())
    def test_symlink(self):
        p=self.legacy/self.name;p.parent.mkdir();p.symlink_to(self.root/'candidate');self.assertEqual(i.audit(self.legacy)['rows'][0]['state'],'unsafe')
class Recovery(Fixture):
    def test_stage(self):
        p=r.plan(self.legacy,self.locate());dest=self.base/'recovery';out=r.stage(self.legacy,self.root,dest,p);self.assertEqual(out['staged'],[self.name]);self.assertEqual((dest/self.name).read_bytes(),self.data);self.assertFalse((self.legacy/self.name).exists())
    def test_pending(self):
        (self.root/'candidate').unlink();p=r.plan(self.legacy,self.locate());out=r.stage(self.legacy,self.root,self.base/'recovery',p);self.assertEqual(out['pending'],[self.name])
    def test_changed(self):
        p=r.plan(self.legacy,self.locate());(self.root/'candidate').write_bytes(b'wrong');dest=self.base/'recovery'
        with self.assertRaises(ValueError):r.stage(self.legacy,self.root,dest,p)
        self.assertFalse(dest.exists())
    def test_protected(self):
        with self.assertRaises(ValueError):r.stage(self.legacy,self.root,self.root/'recovery',r.plan(self.legacy,self.locate()))
    def test_target(self):
        p=r.plan(self.legacy,self.locate());p['items'][0]['path']='other'
        with self.assertRaises(ValueError):r.stage(self.legacy,self.root,self.base/'recovery',p)
    def test_incomplete(self):
        p=r.plan(self.legacy,self.locate());p['items']=[]
        with self.assertRaises(ValueError):r.stage(self.legacy,self.root,self.base/'recovery',p)
class Evidence(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.path=Path(self.tmp.name)/'ledger.sqlite';self.h='a'*64;e.start(self.path,self.h)
    def record(self,index,result='pass',blocker=None):
        step,checks=e.STEPS[index];return e.record(self.path,step,result,{k:True for k in checks} if result=='pass' else {},blocker=blocker,release_hash=self.h)
    def test_order(self):
        with self.assertRaises(ValueError):self.record(2)
        self.assertEqual(e.status(self.path)['next_step'],'isolate')
    def test_sequence(self):
        for n in range(len(e.STEPS)):out=self.record(n)
        self.assertTrue(out['sequence_complete']);self.assertFalse(out['physical_verified']);self.assertEqual(out,e.status(self.path))
    def test_blocked(self):
        self.record(0);out=self.record(1,'blocked','login');self.assertTrue(out['stopped']);self.assertIsNone(out['next_step'])
        with self.assertRaises(ValueError):self.record(1)
    def test_checks(self):
        with self.assertRaises(ValueError):e.record(self.path,'isolate','pass',{'manifest_checked':True},release_hash=self.h)
    def test_unknown_fields(self):
        with self.assertRaises(ValueError):e.record(self.path,'isolate','pass',{'manifest_checked':True,'isolated_copy':True,'token':'SECRET'},release_hash=self.h)
    def test_wrong_release(self):
        with self.assertRaises(ValueError):e.record(self.path,'isolate','pass',{},release_hash='b'*64)
    def test_tamper(self):
        self.record(0)
        with closing(sqlite3.connect(self.path)) as db, db:db.execute("UPDATE events SET hash='bad'")
        with self.assertRaises(ValueError):e.status(self.path)
    def test_head(self):
        head=self.record(0)['head'];self.record(1)
        with self.assertRaises(ValueError):e.status(self.path,head)
        self.assertEqual(e.status(self.path,e.status(self.path)['head'])['next_step'],'push-normal')
    def test_no_overwrite(self):
        with self.assertRaises(FileExistsError):e.start(self.path,self.h)
    def test_physical_linux(self):
        with patch.object(e.platform,'system',return_value='Linux'):
            with self.assertRaises(ValueError):e.start(self.path.with_name('real'),self.h,mode='operator_declaration')
    def test_private(self):
        self.path.chmod(0o644)
        with self.assertRaises(ValueError):e.status(self.path)
class Desk(unittest.TestCase):
    def test_plan_order(self):
        x=d.acceptance_plan();self.assertEqual([x['id'] for x in x['kroki']],[s for s,_ in e.STEPS])
    def test_cli_no_consent(self):self.assertEqual(d.main(['start','--ledger','unused']),2)
    def test_cli_plan(self):
        p=subprocess.run([sys.executable,'-m','jarvis_hw.recovery_desk_v209','plan-m1'],capture_output=True,check=True,cwd=BASE);self.assertFalse(json.loads(p.stdout)['siec'])
    def test_cli_sim(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'session.sqlite';base=['--ledger',str(p),'--confirm-declaration'];self.assertEqual(d.main(['start',*base]),0);self.assertEqual(d.main(['record',*base,'--step','isolate','--result','pass','--check','manifest_checked','--check','isolated_copy']),0);self.assertEqual(e.status(p)['next_step'],'demo')
if __name__=='__main__':unittest.main()
