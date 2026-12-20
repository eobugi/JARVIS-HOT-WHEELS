import json,sqlite3,tempfile,unittest,os
from pathlib import Path
from contextlib import closing
from jarvis_hw import delivery_queue_v125 as q, delivery_worker_v126 as w, auction_state_v122 as j, capture_approval_v151 as a
from jarvis_hw.transfer import encoded
from test_v120_124 import packet,PROFILE,NOW,CAP2,NOW2
import test_v150_154 as capture_tests

class QueueSetup(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.d=Path(t.name);self.j=self.d/'journal';self.q=self.d/'outbox'
        j.ingest(self.j,packet(),PROFILE,NOW);q.sync(self.q,self.j,NOW);self.id=q.rows(self.q)[0]['id'];self.calls=[]
    def sql(self,sql,args=()):
        with closing(sqlite3.connect(self.q)) as c,c:c.execute(sql,args)
    def dispatch(self,**kw):
        return w.dispatch(self.q,self.j,NOW,lambda x:self.calls.append(x) or {'state':'accepted','provider_id':'r'},allow_synthetic=True,**kw)

class V305(QueueSetup):
    def test_missing_read_does_not_create(self):
        self.q.unlink()
        for f in (lambda:q.rows(self.q),lambda:q.claim(self.q,self.id,NOW),lambda:q.finish(self.q,self.id,NOW,'failed')):
            with self.assertRaises(ValueError):f()
            self.assertFalse(self.q.exists())
    def test_existing_empty_refused(self):
        self.q.unlink();self.q.touch()
        with self.assertRaises(ValueError):q.sync(self.q,self.j,NOW)
        self.assertEqual(self.q.stat().st_size,0)
    def test_extra_trigger_refused(self):
        self.sql('CREATE TRIGGER unexpected AFTER UPDATE ON outbox BEGIN SELECT 1; END')
        with self.assertRaises(ValueError):q.claim(self.q,self.id,NOW)
    def test_symlink_refused(self):
        p=self.d/'real';self.q.rename(p);self.q.symlink_to(p)
        with self.assertRaises(ValueError):q.rows(self.q)

class V306(QueueSetup):
    def test_bad_attempts_blocked(self):
        self.sql("UPDATE outbox SET attempts=4")
        with self.assertRaises(ValueError):q.claim(self.q,self.id,NOW)
    def test_payload_id_mismatch(self):
        i=q.rows(self.q)[0]['intent'];i['event_id']='0'*64;self.sql('UPDATE outbox SET payload=?',(encoded(i),))
        with self.assertRaises(ValueError):q.rows(self.q)
    def test_noncanonical_payload(self):
        i=q.rows(self.q)[0]['intent'];self.sql('UPDATE outbox SET payload=?',(json.dumps(i).encode(),))
        with self.assertRaises(ValueError):q.rows(self.q)
    def test_duplicate_provider_rolls_back(self):
        q.claim(self.q,self.id,NOW);q.finish(self.q,self.id,NOW,'accepted',provider_id='r');j.ingest(self.j,packet(CAP2),PROFILE,NOW2);q.sync(self.q,self.j,NOW2)
        other=next(r['id'] for r in q.rows(self.q) if r['id']!=self.id);q.claim(self.q,other,NOW2)
        with self.assertRaises(ValueError):q.finish(self.q,other,NOW2,'accepted',provider_id='r')
        self.assertEqual(next(r for r in q.rows(self.q) if r['id']==other)['state'],'sending')

class V307(QueueSetup):
    def test_sync_unbound_payload(self):
        i=q.rows(self.q)[0]['intent'];i['title']='changed';self.sql('UPDATE outbox SET payload=?',(encoded(i),))
        with self.assertRaises(ValueError):q.sync(self.q,self.j,NOW)
    def test_preflight_invalid_priority(self):
        i=q.rows(self.q)[0]['intent'];del i['priority'];self.sql('UPDATE outbox SET payload=?',(encoded(i),))
        with self.assertRaises(ValueError):self.dispatch()
        self.assertFalse(self.calls)
    def test_preflight_extra_event(self):
        i=q.rows(self.q)[0]['intent'];i['event_id']='0'*64
        self.sql('INSERT INTO outbox VALUES (?,?,?,0,?,NULL,NULL,NULL)',(i['event_id'],encoded(i),'pending',NOW))
        with self.assertRaises(ValueError):self.dispatch()
        self.assertFalse(self.calls)

class V308(QueueSetup):
    def test_changed_after_claim(self):
        n=0
        def clock():
            nonlocal n;n+=1
            if n==2:self.sql('UPDATE outbox SET attempts=2')
            return NOW
        with self.assertRaises(ValueError):self.dispatch(clock=clock)
        self.assertFalse(self.calls)
    def test_replaced_after_claim(self):
        n=0
        def clock():
            nonlocal n;n+=1
            if n==2:
                self.q.rename(self.d/'old');self.q.write_bytes((self.d/'old').read_bytes())
            return NOW
        with self.assertRaises(ValueError):self.dispatch(clock=clock)
        self.assertFalse(self.calls)
    def test_mutation_after_transport(self):
        def transport(x):
            self.calls.append(x);self.sql('UPDATE outbox SET attempts=2');return {'state':'accepted','provider_id':'r'}
        with self.assertRaises(ValueError):w.dispatch(self.q,self.j,NOW,transport,allow_synthetic=True)
        self.assertEqual(len(self.calls),1);self.assertEqual(q.rows(self.q)[0]['state'],'sending')
        self.assertEqual(self.dispatch(),[]);self.assertEqual(len(self.calls),1)
    def test_finish_expected_atomic(self):
        q.claim(self.q,self.id,NOW);claim=q.rows(self.q)[0];self.sql('UPDATE outbox SET attempts=2')
        with self.assertRaises(ValueError):q.finish(self.q,self.id,NOW,'accepted',provider_id='r',expected=claim,expected_identity=q.identity(self.q))

class V309(capture_tests.Setup):
    def test_selection_not_aliased(self):
        s=self.init();p=a.prepare(self.cfg,self.dir,s,25,NOW,confirmed=True);s['title']='changed'
        self.assertNotEqual(p['selection']['title'],s['title']);a.verify(self.cfg,self.dir,p,NOW,'SEND '+p['approval_code'])
    def test_verify_not_aliased(self):
        p=self.approve();e,permit=a.verify(self.cfg,self.dir,p,NOW,'SEND '+p['approval_code']);p['permit']['title']='changed';p['evidence']['review']['quantity']=999
        self.assertNotEqual(permit['title'],'changed');self.assertEqual(e['review']['quantity'],25)
    def test_malformed_nested_approval(self):
        p=self.approve();p['evidence']={}
        with self.assertRaises(ValueError):a.verify(self.cfg,self.dir,p,NOW,'SEND '+p['approval_code'])
    def test_malformed_selection(self):
        self.init()
        with self.assertRaises(ValueError):a.prepare(self.cfg,self.dir,{},25,NOW,confirmed=True)
