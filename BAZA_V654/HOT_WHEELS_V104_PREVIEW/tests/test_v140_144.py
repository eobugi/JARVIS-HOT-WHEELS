import copy,json,os,sqlite3,subprocess,sys,tempfile,unittest,hashlib
from pathlib import Path
from contextlib import closing
from jarvis_hw import monitor_config_v140 as c,attempt_status_v141 as a,one_shot_receipt_v142 as r,durable_schedule_v143 as s,monitor_operator_v144 as o,one_shot_v137 as old
from test_v120_124 import PROFILE,NOW

L='123456789012'; R='a'*30; H='b'*64
T1='2026-12-11T09:00:31+01:00';T2='2026-12-11T09:01:01+01:00'
class Temp(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.d=Path(self.tmp.name);self.cfg=dict(schema=c.SCHEMA,profile=copy.deepcopy(PROFILE),query='Hot Wheels Sammlung',interval_seconds=30,max_reads=2);self.ledger=self.d/'one_shot.sqlite';self.journal=self.d/'receipts.sqlite';self.schedule=self.d/'schedule.sqlite';self.config=self.d/'config.json'
    def tearDown(self):self.tmp.cleanup()
    def attempt(self,priority='urgent',state='accepted',provider=R):
        with old.store(self.ledger) as db:db.execute('INSERT INTO attempts VALUES (?,?,?,?,?,?)',(L,priority,H,NOW,state,provider))
    def tick(self,t=NOW,read=lambda _: {'state':'received'},**kw):return s.tick(self.schedule,self.cfg,t,read=read,authorized=kw.get('authorized',True))
    def start(self):s.start(self.schedule,self.cfg,NOW,authorized=True)
    def poll(self,t=NOW,poll=lambda x:{'state':'acknowledged','receipt':x},**kw):return r.poll_once(self.ledger,self.journal,L,t,poll=poll,authorized=kw.get('authorized',True))
class V140(Temp):
    def test_roundtrip(self):self.assertEqual(c.create(self.config,self.cfg,approved=True),c.validate(c.load(self.config)));self.assertEqual(self.config.stat().st_mode&0o777,0o600)
    def test_no_overwrite(self):c.create(self.config,self.cfg,approved=True);self.assertRaises(FileExistsError,c.create,self.config,self.cfg,approved=True)
    def test_no_approval(self):self.assertRaises(ValueError,c.create,self.config,self.cfg);self.assertFalse(self.config.exists())
    def test_extra_secret_field(self):self.cfg['token']='fake';self.assertRaises(ValueError,c.validate,self.cfg)
    def test_invalid_policy(self):self.cfg['profile']['policy']['max_total_cents']=-1;self.assertRaises(ValueError,c.validate,self.cfg)
    def test_duplicate_keys(self):self.config.write_text('{"query":"a","query":"b"}');self.config.chmod(0o600);self.assertRaises(ValueError,c.load,self.config)
    def test_permissions(self):c.create(self.config,self.cfg,approved=True);self.config.chmod(0o644);self.assertRaises(ValueError,c.load,self.config)
    def test_symlink(self):c.create(self.config,self.cfg,approved=True);p=self.d/'link';p.symlink_to(self.config);self.assertRaises(ValueError,c.load,p)
class V141(Temp):
    def test_public_redacts(self):self.attempt();raw=self.ledger.read_bytes();x=a.public_status(self.ledger);self.assertEqual(x[0]['state'],'accepted');self.assertTrue(x[0]['receipt_poll_possible']);self.assertNotIn(R,json.dumps(x));self.assertNotIn(H,json.dumps(x));self.assertEqual(raw,self.ledger.read_bytes())
    def test_missing_no_create(self):self.assertRaises(FileNotFoundError,a.inspect,self.ledger);self.assertFalse(self.ledger.exists())
    def test_wrong_db(self):sqlite3.connect(self.ledger).close();self.ledger.chmod(0o600);self.assertRaises(ValueError,a.inspect,self.ledger)
    def test_sending(self):self.attempt(state='sending',provider=None);self.assertFalse(a.public_status(self.ledger)[0]['receipt_poll_possible'])
    def test_bad_provider(self):self.attempt(provider='bad!');self.assertRaises(ValueError,a.inspect,self.ledger)
    def test_ledger_perms(self):self.attempt();self.ledger.chmod(0o644);self.assertRaises(ValueError,a.inspect,self.ledger)
class V142(Temp):
    def test_ack_persistent(self):self.attempt();raw=self.ledger.read_bytes();self.assertEqual(self.poll(),'acknowledged');self.assertEqual(self.poll(T1,lambda _:self.fail('second poll')),'acknowledged');self.assertEqual(raw,self.ledger.read_bytes())
    def test_throttle(self):self.attempt();self.assertEqual(self.poll(poll=lambda x:{'state':'pending','receipt':x}),'pending');self.assertEqual(self.poll(poll=lambda _:self.fail('poll throttled')),'throttled');self.assertEqual(self.poll(T1),'acknowledged')
    def test_wrong_receipt(self):self.attempt();self.assertEqual(self.poll(poll=lambda _:{'state':'acknowledged','receipt':'z'*30}),'unknown')
    def test_no_authorization(self):self.attempt();self.assertRaises(ValueError,self.poll,authorized=False);self.assertFalse(self.journal.exists())
    def test_normal_not_pollable(self):self.attempt(priority='normal');self.assertRaises(ValueError,self.poll)
    def test_expired_terminal(self):self.attempt();self.assertEqual(self.poll(poll=lambda x:{'state':'expired','receipt':x}),'expired');self.assertEqual(self.poll(T1,lambda _:self.fail('expired')),'expired')
    def test_rollback(self):self.attempt();self.poll(T1);self.assertRaises(ValueError,self.poll,NOW)
    def test_crash_reserved(self):self.attempt();self.assertRaises(KeyboardInterrupt,self.poll,poll=lambda _:(_ for _ in ()).throw(KeyboardInterrupt()));self.assertEqual(self.poll(),'throttled');self.assertEqual(self.poll(T1),'acknowledged')
class V143(Temp):
    def test_resume_and_budget(self):self.start();self.assertEqual(self.tick(),'received');self.assertEqual(self.tick(),'not_due');self.assertEqual(self.tick(T1),'received');self.assertEqual(self.tick(T2,lambda _:self.fail('budget')),'complete')
    def test_config_binding(self):self.start();self.cfg['query']='different';self.assertRaises(ValueError,self.tick)
    def test_stop(self):self.start();s.stop(self.schedule);self.assertEqual(self.tick(read=lambda _:self.fail('stopped')),'stopped')
    def test_error_blocks(self):self.start();self.assertEqual(self.tick(read=lambda _:1/0),'unavailable');self.assertEqual(self.tick(T1),'previous_read_unresolved')
    def test_crash_blocks(self):self.start();self.assertRaises(KeyboardInterrupt,self.tick,read=lambda _:(_ for _ in ()).throw(KeyboardInterrupt()));self.assertEqual(self.tick(T1),'previous_read_unresolved')
    def test_no_approval(self):self.assertRaises(ValueError,s.start,self.schedule,self.cfg,NOW);self.assertFalse(self.schedule.exists());self.start();self.assertRaises(ValueError,self.tick,authorized=False)
    def test_no_reset(self):self.start();self.assertRaises(ValueError,self.start)
    def test_clock(self):self.start();self.assertEqual(self.tick('2026-12-11T08:00:00+01:00'),'clock_blocked')
class V144(Temp):
    def test_empty(self):x=o.status(self.cfg,self.d);self.assertFalse(x['siec']);self.assertFalse(x['harmonogram']['istnieje']);self.assertEqual(list(self.d.iterdir()),[])
    def test_integration(self):self.attempt();self.poll();self.start();self.tick();before={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in self.d.iterdir()};x=o.status(self.cfg,self.d);self.assertEqual(x['potwierdzenia'][0]['stan'],'acknowledged');self.assertEqual(x['harmonogram']['odczyty'][0]['stan'],'received');self.assertNotIn(R,json.dumps(x));self.assertNotIn(H,json.dumps(x));self.assertEqual(before,{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in self.d.iterdir()})
    def test_cli(self):c.create(self.config,self.cfg,approved=True);p=subprocess.run([sys.executable,'-m','jarvis_hw.monitor_operator_v144','--config',str(self.config),'--state-dir',str(self.d)],capture_output=True);self.assertEqual(p.returncode,0,p.stderr);self.assertFalse(json.loads(p.stdout)['wysylka'])
    def test_wrong_config(self):self.start();self.cfg['query']='changed';self.assertFalse(o.status(self.cfg,self.d)['harmonogram']['zgodny_profil'])
    def test_invalid_journal(self):self.journal.write_bytes(b'bad');self.journal.chmod(0o600);self.assertRaises(sqlite3.DatabaseError,o.status,self.cfg,self.d)
    def test_receipt_mismatch(self):
        self.attempt();self.poll()
        with closing(sqlite3.connect(self.journal)) as db, db:db.execute('UPDATE receipts SET receipt=?',('z'*30,))
        self.assertRaises(ValueError,o.status,self.cfg,self.d)
    def test_receipt_without_attempt(self):
        self.attempt();self.poll();self.ledger.unlink();self.assertRaises(ValueError,o.status,self.cfg,self.d)
