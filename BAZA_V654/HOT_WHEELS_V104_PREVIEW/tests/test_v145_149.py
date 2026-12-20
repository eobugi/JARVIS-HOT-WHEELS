import base64,copy,json,sqlite3,subprocess,sys,tempfile,unittest
from pathlib import Path
from contextlib import closing
from jarvis_hw import capture_record_v145 as r,capture_diff_v146 as d,scheduled_capture_v147 as s,capture_audit_v148 as a,capture_operator_v149 as o,monitor_config_v140 as c,durable_schedule_v143 as schedule
from jarvis_hw.workflow import digest
from test_v120_124 import CAP,NOW,PROFILE
from test_v130_134 import sample
T1='2026-12-11T09:00:31+01:00';T2='2026-12-11T09:01:01+01:00';T3='2026-12-11T09:01:02+01:00'

def result(t=NOW,raw=None):
    raw=sample()[0] if raw is None else raw
    return dict(state='received',raw=raw,captured_at=t,raw_sha256=digest(raw))
class Temp(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.dir=Path(self.tmp.name);self.cfg=dict(schema=c.SCHEMA,profile=copy.deepcopy(PROFILE),query='Hot Wheels Sammlung',interval_seconds=30,max_reads=2)
    def tearDown(self):self.tmp.cleanup()
    def record(self,n=1,t=NOW,raw=None,mode='fixture'):
        return r.build(self.cfg,n,t,t,result(t,raw),mode=mode)
    def start(self):s.start(self.cfg,self.dir,NOW,authorized=True)
    def tick(self,t=NOW,**kw):
        args=dict(clock=lambda:t,capture=lambda q:result(t),mode='fixture',authorized=True);args.update(kw);return s.tick(self.cfg,self.dir,t,**args)
class V145(Temp):
    def test_roundtrip(self):
        x=self.record();r.save(self.dir,self.cfg,x);self.assertEqual(r.load(self.dir,self.cfg,1),x);self.assertEqual(r.verify(self.cfg,x)['rows'][0]['bid_cents'],4000);self.assertFalse(x['prices_are_sold']);self.assertEqual((self.dir/'0001.json').stat().st_mode&0o777,0o600)
    def test_empty_response(self):
        self.assertRaises(ValueError,self.record,raw=b'{}');self.assertEqual(self.record(raw=b'{"total":0}')['rows'],0)
    def test_hash(self):
        x=self.record();x['raw_sha256']='a'*64;self.assertRaises(ValueError,r.verify,self.cfg,x)
    def test_clock(self):self.assertRaises(ValueError,r.build,self.cfg,1,T1,T1,result(NOW),mode='fixture')
    def test_duplicate_keys(self):self.assertRaises(ValueError,self.record,raw=b'{"itemSummaries":[],"itemSummaries":[]}')
    def test_config(self):
        x=self.record();self.cfg['query']='Different';self.assertRaises(ValueError,r.verify,self.cfg,x)
    def test_no_overwrite(self):
        x=self.record();r.save(self.dir,self.cfg,x);self.assertRaises(FileExistsError,r.save,self.dir,self.cfg,x)
    def test_symlink(self):
        p=self.dir/'0001.json';p.symlink_to(self.dir/'elsewhere');self.assertRaises(ValueError,r.load,self.dir,self.cfg,1)
    def test_noncanonical(self):
        p=self.dir/'0001.json';r.save(self.dir,self.cfg,self.record());p.write_bytes(p.read_bytes()+b' ');self.assertRaises(ValueError,r.load,self.dir,self.cfg,1)
class V146(Temp):
    def test_review_only(self):
        x=d.compare(self.cfg,self.record(),NOW);row=x['rows'][0];self.assertTrue(row['review_candidate']);self.assertFalse(row['eligible_for_alarm']);self.assertEqual(row['total_cents'],4500)
    def test_change(self):
        raw=sample(currentBidPrice={'value':'42.00','currency':'EUR'})[0];x=d.compare(self.cfg,self.record(2,T1,raw),T1,self.record());self.assertEqual(x['rows'][0]['changed_fields'],['bid_cents']);self.assertEqual(x['rows'][0]['total_cents'],4700)
    def test_absence(self):
        x=d.compare(self.cfg,self.record(2,T1,b'{"itemSummaries":[],"next":"page2"}'),T1,self.record());self.assertEqual(x['not_seen'],['123456789012']);self.assertTrue(x['has_next']);self.assertFalse(x['prices_are_sold'])
    def test_unknown_shipping(self):
        x=d.compare(self.cfg,self.record(raw=sample(shippingOptions=[])[0]),NOW);self.assertIsNone(x['rows'][0]['total_cents']);self.assertFalse(x['rows'][0]['review_candidate'])
    def test_stale(self):self.assertRaises(ValueError,d.compare,self.cfg,self.record(),'2026-12-11T09:06:01+01:00')
    def test_future(self):self.assertRaises(ValueError,d.compare,self.cfg,self.record(),CAP)
    def test_mixed(self):self.assertRaises(ValueError,d.compare,self.cfg,self.record(2,T1,mode='authorized_read'),T1,self.record())
class V147(Temp):
    def test_bounds(self):
        self.start();self.assertEqual(self.tick()['state'],'received');self.assertEqual(self.tick()['state'],'not_due');self.assertEqual(self.tick(T1)['state'],'received');self.assertEqual(self.tick(T2)['state'],'complete');self.assertEqual(len(a.audit(self.cfg,self.dir)['records']),2)
    def test_explicit(self):self.assertRaises(ValueError,s.start,self.cfg,self.dir,NOW);self.assertFalse((self.dir/'captures').exists());self.start();self.assertRaises(ValueError,self.tick,authorized=False)
    def test_failed(self):
        self.start();self.assertEqual(self.tick(capture=lambda q:{'state':'unavailable'})['state'],'unavailable');self.assertEqual(self.tick(T1)['state'],'previous_read_unresolved');self.assertFalse(list((self.dir/'captures').iterdir()))
    def test_interrupt(self):
        self.start()
        def interrupt(q):raise KeyboardInterrupt
        self.assertRaises(KeyboardInterrupt,self.tick,capture=interrupt);self.assertEqual(self.tick(T1)['state'],'previous_read_unresolved')
    def test_bad_evidence(self):
        self.start();self.assertEqual(self.tick(capture=lambda q:result(T1))['state'],'unavailable');self.assertFalse(list((self.dir/'captures').iterdir()))
    def test_stop(self):
        self.start();schedule.stop(self.dir/'schedule.sqlite');self.assertEqual(self.tick()['state'],'stopped')
    def test_mixed(self):
        self.start();self.tick();self.assertRaises(ValueError,self.tick,T1,mode='authorized_read')
    def test_live_mock(self):
        self.start();calls=[]
        def transport(req):calls.append(req);return 200,sample()[0],{}
        x=s.live_tick(self.cfg,self.dir,NOW,clock=lambda:NOW,env={'JARVIS_EBAY_ACCESS_TOKEN':'fake'},request=transport,authorized=True);self.assertEqual(x['state'],'received');self.assertEqual(len(calls),1);self.assertEqual(calls[0].get_method(),'GET');self.assertFalse(x['push']);self.assertFalse(a.audit(self.cfg,self.dir)['records'][0]['source_authenticated'])
class V148(Temp):
    def test_missing(self):
        self.start();self.tick();(self.dir/'captures'/'0001.json').unlink();x=a.audit(self.cfg,self.dir);self.assertIn('missing_capture',x['issues']);self.assertRaises(ValueError,self.tick,T1)
    def test_orphan(self):
        self.start();r.save(self.dir/'captures',self.cfg,self.record());self.assertIn('orphan_capture',a.audit(self.cfg,self.dir)['issues'])
    def test_uncommitted(self):
        self.start();self.tick();p=self.dir/'schedule.sqlite'
        with closing(sqlite3.connect(p)) as db, db:db.execute("UPDATE reads SET state='reserved'")
        self.assertIn('capture_without_committed_read',a.audit(self.cfg,self.dir)['issues'])
    def test_wrong_binding(self):
        self.start();self.tick();p=self.dir/'schedule.sqlite'
        with closing(sqlite3.connect(p)) as db, db:db.execute('UPDATE reads SET at=?',(T1,))
        self.assertIn('invalid_capture',a.audit(self.cfg,self.dir)['issues'])
    def test_tamper(self):
        self.start();self.tick();p=self.dir/'captures'/'0001.json';x=json.loads(p.read_bytes());x['raw_b64']='!!!!';p.write_text(json.dumps(x));self.assertIn('invalid_capture',a.audit(self.cfg,self.dir)['issues'])
    def test_unexpected(self):
        self.start();(self.dir/'captures'/'other').touch();self.assertIn('unexpected_capture_file',a.audit(self.cfg,self.dir)['issues'])
class V149(Temp):
    def test_status(self):
        self.start();self.tick();x=o.status(self.cfg,self.dir,NOW);self.assertTrue(x['spojnosc']);self.assertFalse(x['wysylka']);self.assertNotIn('raw_b64',json.dumps(x));self.assertTrue(x['ostatnie_wyniki']['rows'][0]['review_candidate'])
    def test_stale(self):
        self.start();self.tick();self.assertIsNone(o.status(self.cfg,self.dir,'2026-12-11T09:06:01+01:00')['ostatnie_wyniki'])
    def test_error_no_candidates(self):
        self.start();self.tick();self.tick(T1,capture=lambda q:{});self.assertIsNone(o.status(self.cfg,self.dir,T1)['ostatnie_wyniki'])
    def test_no_approval_cli(self):
        x=subprocess.run([sys.executable,'-m','jarvis_hw.capture_operator_v149','--config',str(self.dir/'cfg'),'--state-dir',str(self.dir),'tick'],capture_output=True);self.assertEqual(x.returncode,2);self.assertFalse((self.dir/'schedule.sqlite').exists())
    def test_cli_status(self):
        self.start();p=self.dir/'config.json';c.create(p,self.cfg,approved=True);x=subprocess.run([sys.executable,'-m','jarvis_hw.capture_operator_v149','--config',str(p),'--state-dir',str(self.dir),'status'],capture_output=True);self.assertEqual(x.returncode,0,x.stderr);self.assertFalse(json.loads(x.stdout)['wysylka'])
    def test_bounded_run(self):
        self.start();times=iter([NOW,T1]);waits=[];x=o.run_bounded(self.cfg,self.dir,clock=lambda:next(times),wait=waits.append,read=self.tick,authorized=True);self.assertEqual(x['state'],'complete');self.assertEqual(x['states'],['received','received']);self.assertEqual(waits,[30]);self.assertEqual(len(a.audit(self.cfg,self.dir)['records']),2)
    def test_bounded_failure(self):
        self.start();waits=[];x=o.run_bounded(self.cfg,self.dir,clock=lambda:NOW,wait=waits.append,read=lambda t:self.tick(t,capture=lambda q:{}),authorized=True);self.assertEqual(x['state'],'unavailable');self.assertEqual(waits,[])
    def test_bounded_restart(self):
        self.start();self.tick();waits=[];x=o.run_bounded(self.cfg,self.dir,clock=lambda:T1,wait=waits.append,read=self.tick,authorized=True);self.assertEqual(x['state'],'complete');self.assertEqual(x['states'],['received']);self.assertEqual(waits,[])
    def test_bounded_no_approval(self):
        self.start();self.assertRaises(ValueError,o.run_bounded,self.cfg,self.dir,clock=lambda:NOW,wait=lambda _:None,read=self.tick)
