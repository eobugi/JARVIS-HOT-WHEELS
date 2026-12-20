import tempfile, unittest, urllib.parse
from pathlib import Path
from jarvis_hw import auction_watch_v119 as watch, auction_state_v122 as j, delivery_queue_v125 as q, delivery_worker_v126 as w, one_shot_v137 as one, alarm_permit_v136 as permit, capture_delivery_v152 as scheduled, pushover_v127 as push
from test_v120_124 import CAP,NOW,PROFILE,packet,row
from test_v135_139 import evidence
from test_v150_154 import Setup
from test_v125_129 import ENV

class V280(unittest.TestCase):
    def test_bad_offset_minutes(self):
        for suffix in ('+00:60','-01:99','+24:00'):
            with self.subTest(suffix=suffix), self.assertRaises(ValueError):
                watch.timestamp('2026-12-11T09:00:00'+suffix)
    def test_offset_equivalent(self):
        self.assertEqual(watch.timestamp(NOW),watch.timestamp('2026-12-11T08:00:01Z'))
    def test_overflow(self):
        with self.assertRaises(ValueError):watch.timestamp('0001-01-01T00:00:00+01:00')
    def test_end_boundary(self):
        p=packet(rows=[row(ends_at=NOW)])['snapshot'];r=watch.evaluate(p,PROFILE['policy'],NOW)
        self.assertFalse(r['rows'][0]['eligible'])

class V281(unittest.TestCase):
    def setUp(self):
        self.t=tempfile.TemporaryDirectory();self.addCleanup(self.t.cleanup)
        self.j=Path(self.t.name)/'j.db';self.q=Path(self.t.name)/'q.db'
        j.ingest(self.j,packet(),PROFILE,NOW);q.sync(self.q,self.j,NOW);self.calls=[]
    def fake(self,x):self.calls.append(x);return dict(state='accepted',provider_id='r')
    def run_dispatch(self,now=NOW,**kw):return w.dispatch(self.q,self.j,now,self.fake,allow_synthetic=True,**kw)
    def test_clock_stale(self):
        self.assertEqual(self.run_dispatch(clock=lambda:'2026-12-11T09:05:01+01:00'),[]);self.assertEqual(self.calls,[])
        self.assertEqual(q.rows(self.q)[0]['state'],'pending')
    def test_clock_rollback(self):
        self.assertEqual(self.run_dispatch(clock=lambda:CAP),[]);self.assertEqual(self.calls,[])
    def test_after_claim_expiry(self):
        times=iter([NOW,'2026-12-11T09:05:01+01:00'])
        self.assertEqual(self.run_dispatch(clock=lambda:next(times)),['expired']);self.assertFalse(self.calls)
    def test_new_quantity(self):
        at='2026-12-11T09:00:31+01:00';j.ingest(self.j,packet('2026-12-11T09:00:30+01:00',[row(declared_quantity='20')]),PROFILE,at)
        self.assertEqual(self.run_dispatch(at),['accepted']);self.assertEqual(self.calls[0]['declared_quantity'],20)
    def test_normal_no_late_escalation(self):
        cap='2026-12-11T09:07:00+01:00';at='2026-12-11T09:07:01+01:00';j.ingest(self.j,packet(cap),PROFILE,at)
        self.assertEqual(self.run_dispatch(at,clock=lambda:'2026-12-11T09:08:00+01:00'),['expired']);self.assertFalse(self.calls)
    def test_new_journal_head(self):
        def clock():
            j.ingest(self.j,packet('2026-12-11T09:00:30+01:00',[row(bid_cents='100000')]),PROFILE,'2026-12-11T09:00:31+01:00');return '2026-12-11T09:00:31+01:00'
        self.assertEqual(self.run_dispatch(clock=clock),[]);self.assertFalse(self.calls)
    def test_invalid_budget(self):
        for x in (True,0,11):
            with self.subTest(x=x),self.assertRaises(ValueError):self.run_dispatch(max_attempts=x)
    def test_attempt_limit_reduced(self):
        self.assertEqual(w.dispatch(self.q,self.j,NOW,lambda _:dict(state='rejected_retry',retry_after=1),allow_synthetic=True),['retry'])
        self.assertEqual(self.run_dispatch('2026-12-11T09:00:02+01:00',max_attempts=1),['failed']);self.assertFalse(self.calls)

class V282(unittest.TestCase):
    def test_rollback_after_claim(self):
        with tempfile.TemporaryDirectory() as d:
            ev=evidence();p=permit.preview(ev,PROFILE,NOW);path=Path(d)/'db';calls=[]
            times=iter(['2026-12-11T09:00:03+01:00',NOW])
            args=(path,p,ev,PROFILE,'SEND '+p['approval_code'])
            self.assertEqual(one.deliver(*args,clock=lambda:next(times),authorized=True,transport=lambda *a,**k:calls.append(a))['state'],'unknown')
            self.assertEqual(one.deliver(*args,clock=lambda:'2026-12-11T09:00:04+01:00',authorized=True,transport=lambda *a,**k:calls.append(a))['state'],'duplicate_blocked');self.assertFalse(calls)
    def test_same_time_ok(self):
        with tempfile.TemporaryDirectory() as d:
            ev=evidence();p=permit.preview(ev,PROFILE,NOW)
            self.assertEqual(one.deliver(Path(d)/'db',p,ev,PROFILE,'SEND '+p['approval_code'],clock=lambda:NOW,authorized=True,transport=lambda *a,**k:dict(state='accepted',provider_id='x'))['state'],'accepted')

class V283(Setup):
    def run_case(self,times):
        p=self.approve('authorized_read');ad=self.dir/'alarm';ad.mkdir(mode=0o700);calls=[];it=iter(times)
        result=scheduled.send_reviewed(self.cfg,self.dir,ad,p,'SEND '+p['approval_code'],clock=lambda:next(it),authorized=True,transport=lambda *a,**kw:calls.append(kw) or dict(state='accepted',provider_id='abc'))
        return result,calls,p
    def test_guard_refresh(self):
        result,calls,p=self.run_case([NOW,NOW,NOW,'2026-12-11T09:00:11+01:00'])
        self.assertEqual(result['state'],'accepted');self.assertEqual(calls[0]['remaining'],int((watch.timestamp(p['permit']['ends_at'])-watch.timestamp('2026-12-11T09:00:11+01:00')).total_seconds())-20)
    def test_guard_rollback(self):
        result,calls,_=self.run_case([NOW,NOW,'2026-12-11T09:00:11+01:00',NOW]);self.assertEqual(result['state'],'unknown');self.assertFalse(calls)
    def test_guard_late(self):
        result,calls,_=self.run_case([NOW,NOW,NOW,'2026-12-11T09:01:02+01:00']);self.assertEqual(result['state'],'unknown');self.assertFalse(calls)

class V284(unittest.TestCase):
    def simulate(self,priority,remaining,times):
        calls=[];it=iter(times)
        def request(r):
            calls.append(r)
            if r.full_url==push.VALIDATE:return 200,b'{"status":1,"devices":["testiphone"]}',{}
            return 200,b'{"status":1,"receipt":"rrrrrrrrrrrrrrrrrrrrrrrrrrrrrr","request":"q"}',{}
        result=push.send('TEST',priority,remaining=remaining,authorized=True,env=ENV,request=request,monotonic=lambda:next(it));return result,calls
    def test_urgent_shortened(self):
        r,c=self.simulate('urgent',60,[0,12]);self.assertEqual(r['state'],'accepted');self.assertEqual(urllib.parse.parse_qs(c[-1].data.decode())['expire'],['48'])
    def test_urgent_too_late(self):
        r,c=self.simulate('urgent',40,[0,11]);self.assertEqual(r['state'],'failed');self.assertEqual(len(c),1)
    def test_normal_too_late(self):
        r,c=self.simulate('normal',10,[0,10]);self.assertEqual(r['state'],'failed');self.assertEqual(len(c),1)
    def test_monotonic_rollback(self):
        r,c=self.simulate('urgent',60,[4,3]);self.assertEqual(r['state'],'failed');self.assertEqual(len(c),1)
    def test_invalid_remaining(self):
        with self.assertRaises(ValueError):self.simulate('normal',0,[])
    def test_untimed_normal(self):
        r,c=self.simulate('normal',None,[]);self.assertEqual(r['state'],'accepted');self.assertEqual(len(c),2)
