import copy,json,tempfile,unittest,subprocess,sys
from pathlib import Path
from jarvis_hw import listing_review_v135 as r,alarm_permit_v136 as p,one_shot_v137 as d,read_schedule_v138 as s,listing_acceptance_v139 as a
from test_v130_134 import sample
from test_v120_124 import CAP,NOW,CAP2,NOW2,PROFILE

ID='123456789012'
def evidence(cap=CAP,now=NOW):
    raw,_,_,_=sample(cap,now)
    return r.review(raw,cap,ID,25,now,confirmed=True)
class V135(unittest.TestCase):
    def test_view(self):
        rows=r.candidates(sample()[0],CAP,NOW);self.assertEqual(rows[0]['id'],ID);self.assertTrue(rows[0]['review_possible']);self.assertIsNone(rows[0]['declared_quantity'])
    def test_no_review_unknown_cost(self):
        raw=sample(shippingOptions=[])[0];self.assertFalse(r.candidates(raw,CAP,NOW)[0]['review_possible']);self.assertRaises(ValueError,r.review,raw,CAP,ID,25,NOW,confirmed=True)
    def test_review(self):self.assertEqual(evidence()['review']['quantity'],25)
    def test_no_confirmation(self):self.assertRaises(ValueError,r.review,sample()[0],CAP,ID,25,NOW)
    def test_stale(self):self.assertRaises(ValueError,r.candidates,sample()[0],CAP,NOW2)
    def test_unknown_id(self):self.assertRaises(ValueError,r.review,sample()[0],CAP,'123456789999',25,NOW,confirmed=True)
class V136(unittest.TestCase):
    def setUp(self):self.e=evidence();self.p=p.preview(self.e,PROFILE,NOW);self.c='SEND '+self.p['approval_code']
    def test_preview(self):self.assertEqual(self.p['total_cents'],4500);self.assertEqual(self.p['priority'],'normal');self.assertEqual(p.validate(self.p,self.e,PROFILE,NOW,self.c)['listing_id'],ID)
    def test_wrong_code(self):self.assertRaises(ValueError,p.validate,self.p,self.e,PROFILE,NOW,'SEND wrong')
    def test_tamper(self):self.p['quantity']=26;self.assertRaises(ValueError,p.validate,self.p,self.e,PROFILE,NOW,self.c)
    def test_expiry(self):self.assertRaises(ValueError,p.validate,self.p,self.e,PROFILE,'2026-12-11T09:01:02+01:00',self.c)
    def test_policy_change(self):other=copy.deepcopy(PROFILE);other['policy']['max_total_cents']=6000;self.assertRaises(ValueError,p.validate,self.p,self.e,other,NOW,self.c)
    def test_ineligible(self):other=copy.deepcopy(PROFILE);other['policy']['max_total_cents']=100;self.assertRaises(ValueError,p.preview,self.e,other,NOW)
    def test_too_late(self):cap='2026-12-11T09:09:10+01:00';self.assertRaises(ValueError,p.preview,evidence(cap,cap),PROFILE,cap)
    def test_urgency_change(self):cap='2026-12-11T09:07:45+01:00';ev=evidence(cap,cap);permit=p.preview(ev,PROFILE,cap);self.assertRaises(ValueError,p.validate,permit,ev,PROFILE,'2026-12-11T09:08:05+01:00','SEND '+permit['approval_code'])
class Temp(unittest.TestCase):
    def setUp(self):self.tmp=tempfile.TemporaryDirectory();self.dir=Path(self.tmp.name)
    def tearDown(self):self.tmp.cleanup()
class V137(Temp):
    def setUp(self):super().setUp();self.e=evidence();self.p=p.preview(self.e,PROFILE,NOW);self.calls=[];self.db=self.dir/'ledger'
    def transport(self,*args,**kw):self.calls.append((args,kw));return dict(state='accepted',provider_id='ABC123')
    def send(self,**kw):return d.deliver(self.db,self.p,self.e,PROFILE,'SEND '+self.p['approval_code'],clock=kw.pop('clock',lambda:NOW),authorized=kw.pop('authorized',True),transport=kw.pop('transport',self.transport),**kw)
    def test_send(self):self.assertEqual(self.send()['state'],'accepted');self.assertIn('TEST JARVIS',self.calls[0][0][0]);self.assertIn('45,00 EUR',self.calls[0][0][0]);self.assertFalse(self.send().get('acknowledged',False));self.assertEqual(len(self.calls),1)
    def test_cancel(self):self.assertRaises(ValueError,self.send,authorized=False);self.assertFalse(self.db.exists())
    def test_unknown_no_retry(self):self.assertEqual(self.send(transport=lambda *a,**k:1/0)['state'],'unknown');self.assertEqual(self.send()['state'],'duplicate_blocked');self.assertFalse(self.calls)
    def test_failed_no_retry(self):self.assertEqual(self.send(transport=lambda *a,**k:{'state':'failed'})['state'],'failed');self.assertEqual(self.send()['state'],'duplicate_blocked')
    def test_crash_no_retry(self):
        def crash(*a,**k):raise KeyboardInterrupt()
        self.assertRaises(KeyboardInterrupt,self.send,transport=crash);self.assertEqual(self.send()['state'],'duplicate_blocked')
    def test_stale_after_claim(self):
        times=iter([NOW,NOW2]);self.assertEqual(self.send(clock=lambda:next(times))['state'],'unknown');self.assertFalse(self.calls)
    def test_urgent_then_normal_blocked(self):
        ev=evidence(CAP2,NOW2);permit=p.preview(ev,PROFILE,NOW2);self.assertEqual(permit['priority'],'urgent');self.assertEqual(d.deliver(self.db,permit,ev,PROFILE,'SEND '+permit['approval_code'],clock=lambda:NOW2,authorized=True,transport=self.transport)['state'],'accepted');self.assertRaises(ValueError,self.send)
    def test_normal_then_urgent(self):
        self.send();ev=evidence(CAP2,NOW2);permit=p.preview(ev,PROFILE,NOW2);self.assertEqual(d.deliver(self.db,permit,ev,PROFILE,'SEND '+permit['approval_code'],clock=lambda:NOW2,authorized=True,transport=self.transport)['state'],'accepted');self.assertEqual(len(self.calls),2)
    def test_symlink(self):self.db.symlink_to(self.dir/'elsewhere');self.assertRaises(ValueError,self.send)
class V138(unittest.TestCase):
    def run_schedule(self,**kw):
        times=iter([NOW,'2026-12-11T09:00:31+01:00','2026-12-11T09:01:01+01:00']);args=dict(clock=lambda:next(times),wait=lambda _:None,stopped=lambda:False,max_reads=3,interval_seconds=30,authorized=True);args.update(kw);return s.run(args.pop('read',lambda:{'state':'received'}),**args)
    def test_bound(self):x=self.run_schedule();self.assertEqual(x['state'],'complete');self.assertEqual(len(x['reads']),3)
    def test_stop(self):self.assertEqual(self.run_schedule(stopped=lambda:True)['reads'],[])
    def test_spacing(self):self.assertEqual(self.run_schedule(clock=lambda:NOW)['state'],'clock_or_spacing_blocked')
    def test_unavailable(self):self.assertEqual(len(self.run_schedule(read=lambda:{'state':'unavailable'})['reads']),1)
    def test_exception(self):self.assertEqual(self.run_schedule(read=lambda:1/0)['state'],'source_unavailable')
    def test_invalid(self):self.assertRaises(ValueError,self.run_schedule,max_reads=21);self.assertRaises(ValueError,self.run_schedule,authorized=False)
class V139(Temp):
    def run_session(self,answers):
        self.calls=[];self.shown=[];it=iter(answers)
        def read(*a,**k):self.calls.append('GET');return dict(state='received',raw=sample()[0],captured_at=CAP)
        def ask(_):
            x=next(it);return 'SEND '+self.shown[-1]['approval_code'] if x=='APPROVE' else x
        def transport(*a,**k):self.calls.append('POST');return {'state':'accepted','provider_id':'ABC'}
        return a.session(PROFILE,self.dir/'ledger',query='Hot Wheels',clock=lambda:NOW,ask=ask,show=self.shown.append,read=read,transport=transport,env={},evidence_dir=self.dir)
    def test_full(self):self.assertEqual(self.run_session(['ODCZYT',ID,'25','SPRAWDZONE','APPROVE'])['state'],'accepted');self.assertEqual(self.calls,['GET','POST']);self.assertEqual(len(list(self.dir.glob('approval_*.json'))),1)
    def test_no_read(self):self.assertEqual(self.run_session(['STOP'])['state'],'cancelled');self.assertFalse(self.calls)
    def test_no_send(self):self.assertEqual(self.run_session(['ODCZYT',ID,'25','SPRAWDZONE','STOP'])['state'],'cancelled');self.assertEqual(self.calls,['GET']);self.assertFalse((self.dir/'ledger').exists())
    def test_no_review(self):self.assertEqual(self.run_session(['ODCZYT',ID,'25','STOP'])['state'],'cancelled');self.assertEqual(self.calls,['GET'])
    def test_cli_guard(self):x=subprocess.run([sys.executable,'-m','jarvis_hw.listing_acceptance_v139','--profile','x','--state-dir','y'],capture_output=True);self.assertNotEqual(x.returncode,0);self.assertIn(b'Explicit live flag',x.stderr)

    def test_bad_profile_no_read(self):
        def forbidden(*args,**kwargs):self.fail('No read or prompt permitted')
        self.assertRaises(ValueError,a.session,{},self.dir/'ledger',query='Hot Wheels',clock=lambda:NOW,ask=forbidden,show=forbidden,read=forbidden,transport=forbidden,env={},evidence_dir=self.dir)
    def test_terminal_cancel(self):
        import os
        profile=self.dir/'profile.json';profile.write_text(json.dumps(PROFILE));state=self.dir/'state'
        helper=Path(__file__).with_name('terminal_probe_v255.py').resolve()
        root=helper.parents[1]
        env={'PATH':os.defpath,'HOME':str(self.dir),'LANG':'C'}
        result=subprocess.run([sys.executable,'-I','-B',str(helper),str(profile),str(state),str(root)],env=env,capture_output=True,timeout=25)
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertEqual(result.stdout.strip(),b'PTY_CANCEL_OK')
