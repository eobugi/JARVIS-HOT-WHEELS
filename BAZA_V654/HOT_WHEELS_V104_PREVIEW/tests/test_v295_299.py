import os,sqlite3,unittest
from contextlib import closing
from unittest.mock import patch
from jarvis_hw import capture_audit_v148 as audit,capture_record_v145 as rec,durable_schedule_v143 as schedule,capture_operator_v149 as operator,one_shot_v137 as one,alarm_permit_v136 as permit
from test_v145_149 import Temp,NOW,T1
from test_v135_139 import evidence,PROFILE

class Base(Temp):
    def mutate(self,sql,args=()):
        with closing(sqlite3.connect(self.dir/'schedule.sqlite')) as db,db:db.execute(sql,args)
    def forbid(self,*a,**k):self.fail('Unexpected external call')

class V295(Base):
    def test_extra_trigger(self):
        self.start();self.mutate('CREATE TRIGGER unwanted AFTER INSERT ON reads BEGIN SELECT 1; END')
        self.assertRaises(ValueError,audit.audit,self.cfg,self.dir)
    def test_nested_capture(self):
        self.start();self.tick();(self.dir/'captures'/'0001.json').write_text('['*20000+']'*20000)
        self.assertIn('invalid_capture',audit.audit(self.cfg,self.dir)['issues'])
    def test_bounded_bad_db(self):
        self.start()
        for n in range(1,25):self.mutate('INSERT INTO reads VALUES (?,?,?)',(n,NOW,'received'))
        a=audit.audit(self.cfg,self.dir);self.assertEqual(len(a['reads']),21);self.assertFalse(a['ok']);self.assertIn('read_budget_exceeded',a['issues'])

class V296(Base):
    def tick_direct(self,callback=None):return schedule.tick(self.dir/'schedule.sqlite',self.cfg,T1,read=callback or self.forbid,authorized=True)
    def test_gap(self):
        self.start();self.mutate('INSERT INTO reads VALUES (?,?,?)',(2,NOW,'received'))
        self.assertRaises(ValueError,self.tick_direct)
    def test_unresolved_before_last(self):
        self.cfg['max_reads']=3;self.start();self.mutate('INSERT INTO reads VALUES (?,?,?)',(1,NOW,'reserved'));self.mutate('INSERT INTO reads VALUES (?,?,?)',(2,T1,'received'))
        self.assertRaises(ValueError,self.tick_direct)
    def test_empty_db(self):
        p=self.dir/'schedule.sqlite';p.touch(mode=0o600);self.assertRaises(ValueError,self.tick_direct);self.assertEqual(p.stat().st_size,0)
    def test_deleted_during_read(self):
        self.start();p=self.dir/'schedule.sqlite'
        def read(q):p.unlink();return {'state':'received'}
        self.assertRaises(FileNotFoundError,self.tick_direct,read);self.assertFalse(p.exists())
    def test_invalid_stop_flag(self):
        self.start();self.mutate('UPDATE schedule SET stopped=2');self.assertRaises(ValueError,self.tick_direct)

class V297(Base):
    def test_fsync_failure_before_publish(self):
        with patch.object(rec.os,'fsync',side_effect=OSError('synthetic disk error')):
            self.assertRaises(OSError,rec.save,self.dir,self.cfg,self.record())
        self.assertEqual(list(self.dir.iterdir()),[])
    def test_directory_fsync_after_publish(self):
        with patch.object(rec.os,'fsync',side_effect=[None,OSError('synthetic directory error')]):
            self.assertRaises(OSError,rec.save,self.dir,self.cfg,self.record())
        self.assertEqual(rec.load(self.dir,self.cfg,1),self.record());self.assertRaises(FileExistsError,rec.save,self.dir,self.cfg,self.record())
    def test_existing_bytes_unchanged(self):
        rec.save(self.dir,self.cfg,self.record());p=self.dir/'0001.json';b=p.read_bytes()
        self.assertRaises(FileExistsError,rec.save,self.dir,self.cfg,self.record());self.assertEqual(p.read_bytes(),b);self.assertEqual(list(self.dir.iterdir()),[p])
    def test_write_failure_blocks_followup(self):
        self.start()
        with patch.object(rec.os,'fsync',side_effect=OSError('synthetic')):self.assertEqual(self.tick()['state'],'unavailable')
        self.assertEqual(self.tick(T1,capture=self.forbid)['state'],'previous_read_unresolved')

class V298(Base):
    def run_monitor(self,read):return operator.run_bounded(self.cfg,self.dir,clock=lambda:NOW,wait=self.forbid,read=read,authorized=True)
    def test_claim_without_record(self):
        self.start();x=self.run_monitor(lambda t:{'state':'received','audit_ok':True});self.assertEqual(x['state'],'audit_blocked')
    def test_bad_reply(self):
        self.start();self.assertEqual(self.run_monitor(lambda t:None)['state'],'audit_blocked')
    def test_wrong_boolean(self):
        self.start();self.assertEqual(self.run_monitor(lambda t:{'state':'received','audit_ok':1})['state'],'audit_blocked')
    def test_stopped_no_candidates(self):
        self.start();self.tick();schedule.stop(self.dir/'schedule.sqlite');self.assertIsNone(operator.status(self.cfg,self.dir,NOW)['ostatnie_wyniki'])

class V299(Base):
    def send(self,transport=None):
        ev=evidence();p=permit.preview(ev,PROFILE,NOW)
        return one.deliver(self.dir/'ledger',p,ev,PROFILE,'SEND '+p['approval_code'],clock=lambda:NOW,authorized=True,transport=transport or self.forbid)
    def test_public_ledger(self):
        with one.store(self.dir/'ledger'):pass
        (self.dir/'ledger').chmod(0o644);self.assertRaises(ValueError,self.send)
    def test_hardlinked_ledger(self):
        with one.store(self.dir/'ledger'):pass
        os.link(self.dir/'ledger',self.dir/'alias');self.assertRaises(ValueError,self.send)
    def test_corrupt_other_attempt(self):
        with one.store(self.dir/'ledger') as db:db.execute('INSERT INTO attempts VALUES (?,?,?,?,?,?)',('123456789999','normal','b'*64,NOW,'invalid',None))
        self.assertRaises(ValueError,self.send)
    def test_empty_ledger_not_reinitialized(self):
        p=self.dir/'ledger';p.touch(mode=0o600);self.assertRaises(ValueError,self.send);self.assertEqual(p.stat().st_size,0)
    def test_deleted_after_send_not_recreated(self):
        p=self.dir/'ledger'
        def transport(*a,**k):p.unlink();return {'state':'accepted','provider_id':'abc'}
        self.assertRaises(FileNotFoundError,self.send,transport);self.assertFalse(p.exists())
