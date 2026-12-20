import gc,io,json,os,sqlite3,subprocess,sys,tempfile,unittest,warnings,zipfile
from pathlib import Path
from contextlib import closing
from unittest.mock import patch,Mock
from jarvis_hw import runtime_preflight_v215 as pre,ebay_trial_store_v222 as trial,monitor_db_snapshot_v247 as snap,monitor_db_archive_v248 as arc,monitor_db_cli_v249 as cli
from jarvis_hw import scheduled_capture_v147 as cap,monitor_config_v140 as conf,monitor_recovery_v240 as diag,durable_schedule_v143 as schedule
from jarvis_hw.fixture_auction_v230 import configuration,capture,NOW
from jarvis_hw.workflow import digest

class V245(unittest.TestCase):
    def test_preflight_failure_closes(self):
        c=Mock();c.execute.side_effect=sqlite3.OperationalError('test')
        with patch.object(pre,'verify',return_value=dict(complete=True,manifest_sha256='0'*64,matched=1,expected=1)),patch.object(pre.sqlite3,'connect',return_value=c):
            self.assertFalse(pre.preflight('.') ['sqlite'])
        c.close.assert_called_once()
    def test_preflight_success_closes(self):
        c=Mock();c.execute.return_value.fetchone.return_value=(1,)
        with patch.object(pre,'verify',return_value=dict(complete=True,manifest_sha256='0'*64,matched=1,expected=1)),patch.object(pre.sqlite3,'connect',return_value=c):
            self.assertTrue(pre.preflight('.') ['sqlite'])
        c.close.assert_called_once()
    def test_create_failure_closes(self):
        c=Mock();c.__enter__=Mock(return_value=c);c.__exit__=Mock(return_value=False);c.execute.side_effect=sqlite3.OperationalError('test')
        with tempfile.TemporaryDirectory() as d,patch.object(trial.sqlite3,'connect',return_value=c):
            with self.assertRaises(sqlite3.Error):trial.create(Path(d)/'db','0'*64,'simulation','1234abcd','Hot Wheels')
            c.close.assert_called_once();self.assertTrue((Path(d)/'db').exists())
    def test_create_real_success(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'db';trial.create(p,'0'*64,'simulation','1234abcd','Hot Wheels');self.assertEqual(trial.status(p,'0'*64,'simulation')['state'],'new')
class V246(unittest.TestCase):
    def test_no_resource_warning_in_affected_test_fixtures(self):
        # Run affected test methods together in a fresh interpreter, force GC and assert captured warnings.
        code="""import unittest, warnings, gc
from test_v220_224 import V222
from test_v130_134 import *
from test_v140_144 import *
from test_v145_149 import *
with warnings.catch_warnings(record=True) as w:
 warnings.simplefilter('always', ResourceWarning)
 suite=unittest.TestLoader().loadTestsFromNames(['test_v220_224.V222.test_tamper','test_v130_134','test_v140_144','test_v145_149'])
 r=unittest.TextTestRunner().run(suite);del suite;gc.collect()
 assert r.wasSuccessful() and not [x for x in w if issubclass(x.category,ResourceWarning)]
"""
        p=subprocess.run([sys.executable,'-B','-c',code],env=dict(os.environ,PYTHONPATH=str(Path(__file__).resolve().parents[1])+os.pathsep+str(Path(__file__).resolve().parent)),capture_output=True,timeout=40)
        self.assertEqual(p.returncode,0,p.stderr)
    def test_rollback_on_failure(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'db';trial.create(p,'0'*64,'simulation','1234abcd','Hot Wheels')
            with self.assertRaises(RuntimeError):
                with trial.store(p,'0'*64,'simulation') as (db,_):
                    db.execute("UPDATE trial SET state='reading'");raise RuntimeError('test')
            self.assertEqual(trial.status(p,'0'*64,'simulation')['state'],'new')
class Base(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name);self.src=self.root/'session';self.src.mkdir(mode=0o700);self.dest=self.root/'backup';self.dest.mkdir(mode=0o700);self.cfg=configuration();self.db=self.src/'schedule.sqlite';cap.start(self.cfg,self.src,NOW,authorized=True)
    def stop(self):schedule.stop(self.db);return self.anchor()
    def anchor(self):return diag.inspect(self.cfg,self.src)['snapshot_sha256']
    def receive(self):self.assertEqual(cap.tick(self.cfg,self.src,NOW,clock=lambda:NOW,capture=capture,mode='fixture',authorized=True)['state'],'received')
    def seal(self):return arc.seal(self.cfg,self.src,self.dest,self.anchor(),quiescent=True,confirmed=True)
    def alter(self,sql):
        with closing(sqlite3.connect(self.db)) as db,db:db.execute(sql)
class V247(Base):
    def test_stopped_snapshot(self):
        self.receive();h=self.stop();before=snap.inventory(self.src);files,r=snap.snapshot(self.cfg,self.src,h,quiescent=True);self.assertEqual(files,before);self.assertEqual(snap.inventory(self.src),before);self.assertEqual((r['reads'],r['committed'],r['remaining']),(1,1,1))
    def test_active(self):
        with self.assertRaises(ValueError):snap.snapshot(self.cfg,self.src,self.anchor(),quiescent=True)
    def test_consent(self):
        with self.assertRaises(ValueError):snap.snapshot(self.cfg,self.src,self.stop())
    def test_stale(self):
        h=self.anchor();self.stop()
        with self.assertRaises(ValueError):snap.snapshot(self.cfg,self.src,h,quiescent=True)
    def test_reserved(self):
        self.alter("INSERT INTO reads VALUES(1,'2026-12-11T09:00:01+01:00','reserved')");self.stop()
        with self.assertRaises(ValueError):snap.snapshot(self.cfg,self.src,self.anchor(),quiescent=True)
    def test_missing_capture(self):
        self.receive();(self.src/'captures/0001.json').unlink();self.stop()
        with self.assertRaises(ValueError):snap.snapshot(self.cfg,self.src,self.anchor(),quiescent=True)
    def test_sidecar(self):
        self.stop();(self.src/'schedule.sqlite-wal').touch()
        with self.assertRaises(ValueError):snap.inventory(self.src)
    def test_sidecar_before_database_open(self):
        h=self.stop();(self.src/'schedule.sqlite-journal').touch()
        with patch.object(snap,'inspect',side_effect=AssertionError('must not open')):
            with self.assertRaises(ValueError):snap.snapshot(self.cfg,self.src,h,quiescent=True)
    def test_symlink(self):
        self.stop();(self.src/'captures/0001.json').symlink_to(self.db)
        with self.assertRaises(ValueError):snap.inventory(self.src)
    def test_bad_db(self):
        self.stop();files=snap.inventory(self.src);files['schedule.sqlite']=b'not sqlite'
        with self.assertRaises((ValueError,sqlite3.Error)):snap.logical_check(self.cfg,files)
    def test_extra_schema(self):
        self.stop();self.alter('CREATE TABLE other(x)')
        with self.assertRaises(ValueError):snap.logical_check(self.cfg,snap.inventory(self.src))
    def test_changed_source(self):
        h=self.stop();files=snap.inventory(self.src)
        with patch.object(snap,'inventory',side_effect=[files,dict(files,**{'schedule.sqlite':b'new'})]):
            with self.assertRaises(ValueError):snap.snapshot(self.cfg,self.src,h,quiescent=True)
class V248(Base):
    def test_archive_roundtrip(self):
        self.receive();self.stop();before=snap.inventory(self.src);r=self.seal();p=next(self.dest.glob('*.zip'));self.assertEqual(p.stat().st_mode&0o777,0o600);v=arc.verify(self.cfg,p,r['archive_sha256']);self.assertEqual(v['committed'],1);self.assertFalse(v['resume_allowed']);self.assertEqual(before,snap.inventory(self.src))
    def test_duplicate_no_overwrite(self):
        self.stop();self.seal();p=next(self.dest.glob('*.zip'));raw=p.read_bytes()
        with self.assertRaises(FileExistsError):self.seal()
        self.assertEqual(p.read_bytes(),raw);self.assertEqual(len(list(self.dest.iterdir())),1)
    def test_inside_rejected(self):
        self.stop()
        with self.assertRaises(ValueError):arc.seal(self.cfg,self.src,self.src,self.anchor(),quiescent=True,confirmed=True)
    def test_consent_rejected(self):
        self.stop()
        with self.assertRaises(ValueError):arc.seal(self.cfg,self.src,self.dest,self.anchor(),quiescent=True)
    def test_tamper(self):
        self.stop();r=self.seal();p=next(self.dest.glob('*.zip'));p.write_bytes(p.read_bytes()+b'x')
        with self.assertRaises(ValueError):arc.verify(self.cfg,p,r['archive_sha256'])
    def test_wrong_config(self):
        self.stop();r=self.seal();p=next(self.dest.glob('*.zip'));cfg=dict(self.cfg,max_reads=3)
        with self.assertRaises(ValueError):arc.verify(cfg,p,r['archive_sha256'])
    def test_path_traversal(self):
        out=io.BytesIO()
        with zipfile.ZipFile(out,'w') as z:
            for n in ('schedule.sqlite','evidence.json','../escape'):z.writestr(n,b'x')
        raw=out.getvalue()
        with self.assertRaises(ValueError):arc.verify_bytes(self.cfg,raw,digest(raw))
    def test_meta_change_even_with_new_hash(self):
        self.stop();self.seal();p=next(self.dest.glob('*.zip'));out=io.BytesIO()
        with zipfile.ZipFile(p) as old,zipfile.ZipFile(out,'w') as new:
            for n in old.namelist():
                b=old.read(n)
                if n=='evidence.json':b=b.replace(b'"resume_allowed":false',b'"resume_allowed":true')
                new.writestr(n,b)
        raw=out.getvalue()
        with self.assertRaises(ValueError):arc.verify_bytes(self.cfg,raw,digest(raw))
class V249(Base):
    def invoke(self,*args):
        p=self.root/'config.json'
        if not p.exists():conf.create(p,self.cfg,approved=True)
        return subprocess.run([sys.executable,'-B','-m','jarvis_hw.monitor_db_cli_v249','--config',str(p),*args],capture_output=True,timeout=10)
    def test_cli_roundtrip(self):
        h=self.stop();r=self.invoke('seal','--state-dir',str(self.src),'--destination',str(self.dest),'--expected',h,'--writers-stopped','--confirm','SEAL '+h);self.assertEqual(r.returncode,0,r.stderr);a=json.loads(r.stdout);p=next(self.dest.glob('*.zip'));v=self.invoke('verify','--archive',str(p),'--expected',a['archive_sha256']);self.assertEqual(v.returncode,0,v.stderr);self.assertFalse(json.loads(v.stdout)['resume_allowed'])
    def test_cli_no_confirmation(self):
        h=self.stop();r=self.invoke('seal','--state-dir',str(self.src),'--destination',str(self.dest),'--expected',h,'--writers-stopped','--confirm','NO');self.assertEqual(r.returncode,2);self.assertEqual(list(self.dest.iterdir()),[]);self.assertNotIn(str(self.src),r.stdout.decode())
    def test_cli_bad_zip(self):
        p=self.dest/'bad.zip';p.write_bytes(b'bad');p.chmod(0o600);r=self.invoke('verify','--archive',str(p),'--expected',digest(b'bad'));self.assertEqual(r.returncode,2);self.assertFalse(json.loads(r.stdout)['push'])
if __name__=='__main__':unittest.main()
