import json,os,sqlite3,subprocess,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from crash_probe_v256 import run as crash_run
from jarvis_hw import monitor_recovery_v240 as diag,monitor_recovery_plan_v241 as planner,monitor_recovery_archive_v242 as arc,monitor_recovery_stop_v243 as stopper,monitor_recovery_cli_v244 as cli
from jarvis_hw import scheduled_capture_v147 as cap,monitor_config_v140 as conf,capture_select_v150 as select
from jarvis_hw.fixture_auction_v230 import configuration,capture,NOW,ID
T1='2026-12-11T09:00:31+01:00';T2='2026-12-11T09:01:01+01:00'
class Temp(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name);self.dir=self.root/'session';self.dir.mkdir(mode=0o700);self.dest=self.root/'archive';self.dest.mkdir(mode=0o700);self.cfg=configuration();cap.start(self.cfg,self.dir,NOW,authorized=True)
    def tearDown(self):self.tmp.cleanup()
    def tick(self,t=NOW,callback=None):
        def fixture(q):return dict(capture(q),captured_at=t)
        return cap.tick(self.cfg,self.dir,t,clock=lambda:t,capture=callback or fixture,mode='fixture',authorized=True)
    def state(self):return diag.inspect(self.cfg,self.dir)
    def crash(self,point):
        code='''import os,sys
from jarvis_hw import scheduled_capture_v147 as c
from jarvis_hw.fixture_auction_v230 import configuration,capture,NOW
original=c.save
if sys.argv[2]=='after':
 def save(*args):
  original(*args);os._exit(73)
 c.save=save
 callback=capture
else:
 def callback(q):os._exit(73)
c.tick(configuration(),sys.argv[1],NOW,clock=lambda:NOW,capture=callback,mode='fixture',authorized=True)
'''
        r=crash_run(code,str(self.dir),point);self.assertEqual(r.returncode,73,r.stderr)
    def stop(self):
        h=self.state()['snapshot_sha256'];return stopper.stop_checked(self.cfg,self.dir,h,'STOP '+h)
    def invoke(self,*args):
        path=self.root/'config.json'
        if not path.exists():conf.create(path,self.cfg,approved=True)
        return subprocess.run([sys.executable,'-B','-m','jarvis_hw.monitor_recovery_cli_v244','--config',str(path),'--state-dir',str(self.dir),*args],capture_output=True,timeout=10)
class V240(Temp):
    def test_initial(self):self.assertEqual(self.state()['state'],'healthy');self.assertEqual(self.state()['remaining'],2)
    def test_crash_before_capture(self):
        self.crash('before');s=self.state();self.assertEqual(s['state'],'interrupted');self.assertEqual(s['remaining'],1);calls=[];self.assertEqual(self.tick(T1,lambda q:calls.append(q))['state'],'previous_read_unresolved');self.assertEqual(calls,[])
    def test_crash_after_capture(self):
        self.crash('after');s=self.state();self.assertEqual(s['state'],'inconsistent');self.assertIn('capture_without_committed_read',s['issues']);self.assertTrue((self.dir/'captures'/'0001.json').exists());self.assertRaises(ValueError,self.tick,T1);self.assertRaises(ValueError,select.select,self.cfg,self.dir,ID,NOW)
    def test_unavailable(self):self.tick(callback=lambda q:{});self.assertEqual(self.state()['state'],'unavailable')
    def test_complete(self):self.tick();self.tick(T1);s=self.state();self.assertEqual(s['state'],'complete');self.assertEqual(s['remaining'],0);self.assertEqual(len(s['committed']),2)
    def test_missing_capture(self):self.tick();(self.dir/'captures'/'0001.json').unlink();self.assertIn('missing_capture',self.state()['issues'])
    def test_unreadable(self): (self.dir/'schedule.sqlite').write_bytes(b'broken');self.assertEqual(self.state()['state'],'unreadable')
    def test_no_raw(self):self.tick();s=json.dumps(self.state());self.assertNotIn('raw_b64',s);self.assertNotIn('Hot Wheels',s);self.assertNotIn(ID,s)
    def test_readonly(self):self.tick();p=self.dir/'schedule.sqlite';before=p.read_bytes();self.state();self.assertEqual(before,p.read_bytes())
class V241(Temp):
    def p(self,t=NOW):return planner.plan(self.cfg,self.dir,t)
    def test_initial(self):self.assertEqual(self.p()['next_action'],'check_existing_schedule_start_before_authorized_tick')
    def test_wait(self):self.tick();self.assertEqual(self.p()['next_action'],'wait_or_check_clock');self.assertEqual(self.p()['earliest_existing_tick'],'2026-12-11T08:00:31+00:00')
    def test_restart_budget(self):self.tick();self.assertEqual(self.p(T1)['next_action'],'existing_budget_authorized_tick_only');self.tick(T1);self.assertEqual(self.p(T2)['next_action'],'budget_exhausted_no_reset')
    def test_failure_no_retry(self):self.tick(callback=lambda q:{});r=self.p(T1);self.assertFalse(r['automatic_retry']);self.assertFalse(r['alarm_allowed_by_plan']);self.assertEqual(r['next_action'],'stop_worker_preserve_evidence_no_retry')
    def test_stopped(self):self.stop();self.assertEqual(self.p()['next_action'],'stopped_no_restart')
    def test_unreadable(self):(self.dir/'schedule.sqlite').write_bytes(b'bad');self.assertEqual(self.p()['next_action'],'preserve_files_manual_diagnosis')
class V242(Temp):
    def save(self,h=None,d=None):return arc.archive(self.cfg,self.dir,d or self.dest,h or self.state()['snapshot_sha256'])
    def test_roundtrip(self):h=self.state()['snapshot_sha256'];self.assertEqual(self.save(),'saved');p=self.dest/(h+'.json');self.assertEqual(json.loads(p.read_bytes()),self.state());self.assertEqual(p.stat().st_mode&0o777,0o600);self.assertEqual(self.save(),'already_saved')
    def test_stale(self):h=self.state()['snapshot_sha256'];self.tick();self.assertRaises(ValueError,self.save,h);self.assertEqual(list(self.dest.iterdir()),[])
    def test_conflict(self):h=self.state()['snapshot_sha256'];p=self.dest/(h+'.json');p.write_bytes(b'wrong');p.chmod(0o600);self.assertRaises(ValueError,self.save);self.assertEqual(p.read_bytes(),b'wrong')
    def test_symlink(self):h=self.state()['snapshot_sha256'];(self.dest/(h+'.json')).symlink_to(self.root/'no');self.assertRaises(ValueError,self.save)
    def test_inside(self):self.assertRaises(ValueError,self.save,None,self.dir/'captures')
    def test_failure_preserves(self):self.crash('after');p=self.dir/'captures'/'0001.json';raw=p.read_bytes();self.save();self.assertEqual(p.read_bytes(),raw)
class V243(Temp):
    def test_stop(self):self.tick();r=self.stop();self.assertEqual(r['state'],'stopped');self.assertTrue(r['in_flight_not_cancelled']);self.assertEqual(self.state()['remaining'],1);self.assertEqual(self.tick(T1)['state'],'stopped');self.assertRaises(ValueError,select.select,self.cfg,self.dir,ID,NOW)
    def test_stale(self):h=self.state()['snapshot_sha256'];self.tick();self.assertRaises(ValueError,stopper.stop_checked,self.cfg,self.dir,h,'STOP '+h);self.assertFalse(self.state()['stopped'])
    def test_confirmation(self):h=self.state()['snapshot_sha256'];self.assertRaises(ValueError,stopper.stop_checked,self.cfg,self.dir,h,'STOP')
    def test_interrupted_preserved(self):self.crash('before');rows=self.state()['reads'];self.stop();self.assertEqual(self.state()['reads'],rows);self.assertTrue(self.state()['stopped'])
    def test_unreadable(self):(self.dir/'schedule.sqlite').write_bytes(b'bad');self.assertRaises(ValueError,self.stop)
    def test_repeat(self):self.stop();self.assertEqual(self.stop()['state'],'already_stopped')
    def test_db_race(self):
        old=self.state();h=old['snapshot_sha256'];self.tick()
        with patch.object(stopper,'inspect',return_value=old):self.assertRaises(ValueError,stopper.stop_checked,self.cfg,self.dir,h,'STOP '+h)
        self.assertFalse(self.state()['stopped'])
    def test_other_session(self):
        other=self.root/'other';other.mkdir(mode=0o700);cap.start(self.cfg,other,NOW,authorized=True)
        h=self.state()['snapshot_sha256'];self.assertRaises(ValueError,stopper.stop_checked,self.cfg,other,h,'STOP '+h)
    def test_alarm_process_crash_no_duplicate(self):
        from jarvis_hw import one_shot_v137 as one,alarm_permit_v136 as permit,attempt_status_v141 as ledger
        from test_v135_139 import evidence,PROFILE,NOW as at
        path=self.root/'attempt.sqlite'
        code="""import os,sys
from test_v135_139 import evidence,PROFILE,NOW
from jarvis_hw import one_shot_v137 as one,alarm_permit_v136 as permit
e=evidence();p=permit.preview(e,PROFILE,NOW)
def transport(*a,**kw):os._exit(73)
one.deliver(sys.argv[1],p,e,PROFILE,'SEND '+p['approval_code'],clock=lambda:NOW,authorized=True,transport=transport,env={})
"""
        result=crash_run(code,str(path));self.assertEqual(result.returncode,73,result.stderr)
        self.assertEqual(ledger.public_status(path)[0]['state'],'sending')
        e=evidence();p=permit.preview(e,PROFILE,at);calls=[]
        r=one.deliver(path,p,e,PROFILE,'SEND '+p['approval_code'],clock=lambda:at,authorized=True,transport=lambda *a,**kw:calls.append(a),env={})
        self.assertEqual(r['state'],'duplicate_blocked');self.assertEqual(calls,[])
class V244(Temp):
    def test_status(self):r=self.invoke('status');self.assertEqual(r.returncode,0,r.stderr);self.assertEqual(json.loads(r.stdout)['snapshot']['state'],'healthy')
    def test_failure_status(self):self.crash('after');r=self.invoke('status');self.assertEqual(r.returncode,1);self.assertFalse(json.loads(r.stdout)['snapshot']['network'])
    def test_archive_stop(self):h=self.state()['snapshot_sha256'];r=self.invoke('archive','--destination',str(self.dest),'--expected',h);self.assertEqual(r.returncode,0,r.stderr);r=self.invoke('stop','--expected',h,'--confirm','STOP '+h);self.assertEqual(r.returncode,0,r.stderr);self.assertTrue(self.state()['stopped'])
    def test_bad_confirmation(self):h=self.state()['snapshot_sha256'];r=self.invoke('stop','--expected',h,'--confirm','SECRET');self.assertEqual(r.returncode,2);self.assertNotIn(b'SECRET',r.stdout);self.assertFalse(self.state()['stopped'])
