import copy,json,tempfile,unittest,urllib.parse,subprocess,sys
from pathlib import Path
from datetime import timedelta
import test_v320_324 as s
import test_v325_329 as c
from jarvis_hw import opportunity_alert_v334 as a,pushover_v127 as p
from jarvis_hw.auction_watch_v119 import timestamp
from test_v125_129 import ENV

POL=dict(min_profit_cents=100,exceptional_profit_cents=1000,urgent_seconds=60,max_per_cycle=5)
class Base(unittest.TestCase):
    def setUp(self):
        self.snap,self.b,self.now=s.fixture();self.bundles={self.snap['rows'][0]['id']:self.b};self.policy=copy.deepcopy(POL)
    def plan(self):return a.plan(self.snap,s.P,c.P,self.bundles,self.now,s.C,self.policy)
    def cycle(self,path):return a.cycle(path,self.snap,s.P,c.P,self.bundles,self.now,s.C,self.policy)
    def advance(self,seconds=1):self.now=(timestamp(self.now)+timedelta(seconds=seconds)).isoformat(timespec='seconds')
class V330(Base):
    def test_sounds(self):
        for sound,priority in [('incoming','normal'),('cashregister','normal'),('magic','urgent')]:
            def request(req):
                if req.full_url==p.VALIDATE:return 200,b'{"status":1,"devices":["testiphone"]}',{}
                data=urllib.parse.parse_qs(req.data.decode());self.assertEqual(data['sound'],[sound]);self.assertEqual(data['priority'],['2' if priority=='urgent' else '0']);return 200,json.dumps(dict(status=1,request='q',receipt='r'*30)).encode(),{}
            self.assertEqual(p.send('TEST',priority,authorized=True,request=request,env=ENV,remaining=60,monotonic=lambda:0,sound=sound)['state'],'accepted')
    def test_invalid_sound(self):self.assertRaises(ValueError,p.send,'TEST','normal',authorized=True,env=ENV,sound='unknown')
    def test_policy(self):
        for k,v in [('min_profit_cents',0),('exceptional_profit_cents',50),('urgent_seconds',5),('max_per_cycle',True)]:self.assertRaises(ValueError,a.validate_policy,dict(POL,**{k:v}))
class V331(Base):
    def test_exceptional(self):
        i=self.plan()['intents'][0];self.assertEqual(i['sound'],'cashregister');self.assertEqual(i['profit_eur'],'12.00');self.assertIn(i['url'],i['message'])
    def test_interesting(self):self.policy['exceptional_profit_cents']=2000;self.assertEqual(self.plan()['intents'][0]['sound'],'incoming')
    def test_urgent(self):self.policy['urgent_seconds']=3600;self.assertEqual(self.plan()['intents'][0]['sound'],'magic')
    def test_partial(self):
        self.snap,self.b,self.now=c.fixture();self.bundles={self.snap['rows'][0]['id']:self.b};self.policy['urgent_seconds']=3600;i=self.plan()['intents'][0];self.assertEqual((i['sound'],i['quantity'],i['priced']),('incoming',3,2))
    def test_missing_evidence(self):self.bundles={};self.assertEqual(self.plan()['intents'],[])
    def test_profit_floor(self):self.policy.update(min_profit_cents=1300,exceptional_profit_cents=2000);self.assertEqual(self.plan()['intents'],[])
    def test_full_collection(self):
        self.snap,self.b,self.now=c.fixture(q=2);self.bundles={self.snap['rows'][0]['id']:self.b};self.assertEqual(self.plan()['intents'][0]['kind'],'collection')
class V332(Base):
    def test_restart_dedup(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'journal';a.initialize(path);r=self.cycle(path);self.assertEqual(len(r['new_intents']),1);self.advance();r=self.cycle(path);self.assertEqual(len(r['suppressed']),1);self.assertEqual(r['new_intents'],[])
    def test_escalation(self):
        remaining=int((timestamp(self.snap['rows'][0]['ends_at'])-timestamp(self.now)).total_seconds());self.policy['urgent_seconds']=remaining-10
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'journal';a.initialize(path);self.assertEqual(self.cycle(path)['new_intents'][0]['category'],'exceptional');self.advance(15);self.assertEqual(self.cycle(path)['new_intents'][0]['category'],'urgent');self.advance();self.assertEqual(self.cycle(path)['new_intents'],[])
    def test_no_reset(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'journal';self.assertRaises(ValueError,self.cycle,path);a.initialize(path);self.assertRaises(FileExistsError,a.initialize,path)
    def test_replay_and_policy(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'journal';a.initialize(path);self.cycle(path);self.assertRaises(ValueError,self.cycle,path);self.advance();self.policy['urgent_seconds']=3600;self.assertRaises(ValueError,self.cycle,path)
    def test_cap_defers(self):
        snap,b,_=s.fixture(i=123456789013,bid=100);self.snap['rows']+=snap['rows'];self.bundles[snap['rows'][0]['id']]=b;self.policy['max_per_cycle']=1
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'journal';a.initialize(path);r=self.cycle(path);self.assertEqual((len(r['new_intents']),len(r['deferred'])),(1,1));self.advance();r=self.cycle(path);self.assertEqual((len(r['new_intents']),len(r['suppressed'])),(1,1))
class V333(Base):
    def run_monitor(self,path,**kw):
        return a.monitor(path,lambda:dict(snapshot=self.snap,bundles=self.bundles),single_policy=s.P,collection_policy=c.P,costs=s.C,alarm_policy=self.policy,clock=lambda:self.now,wait=self.advance,stopped=lambda:False,max_reads=2,interval_seconds=30,**kw)
    def test_schedule(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'journal';a.initialize(path);r=self.run_monitor(path,authorized=True);self.assertEqual(r['schedule']['state'],'complete');self.assertEqual(len(r['reports']),2);self.assertEqual(len(r['reports'][1]['suppressed']),1)
    def test_no_authorization(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'journal';a.initialize(path);self.assertRaises(ValueError,self.run_monitor,path)
    def test_stale_stops(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'journal';a.initialize(path);self.advance(300);r=self.run_monitor(path,authorized=True);self.assertEqual(r['schedule']['state'],'source_unavailable');self.assertEqual(r['reports'],[])
class V334(Base):
    def test_cli(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);path=root/'journal';base=[sys.executable,'-B','-m','jarvis_hw.opportunity_alert_v334'];r=subprocess.run(base+['init','--journal',str(path)],capture_output=True);self.assertEqual(r.returncode,0,r.stderr)
            args=base+['cycle','--journal',str(path),'--now',self.now]
            for k,v in [('snapshot',self.snap),('single-policy',s.P),('collection-policy',c.P),('bundles',self.bundles),('costs',s.C),('alarm-policy',self.policy)]:
                f=root/(k+'.json');f.write_text(json.dumps(v));args+=['--'+k,str(f)]
            r=subprocess.run(args,capture_output=True);self.assertEqual(r.returncode,0,r.stderr);out=json.loads(r.stdout);self.assertEqual(len(out['new_intents']),1);self.assertFalse(out['notifications_sent'])
