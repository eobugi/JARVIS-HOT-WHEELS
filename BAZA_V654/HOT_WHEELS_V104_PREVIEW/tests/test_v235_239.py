import copy,json,os,subprocess,sys,tempfile,unittest
from pathlib import Path
from jarvis_hw import smoke_report_v235 as parser, smoke_diagnosis_v236 as diag, smoke_review_v237 as review, smoke_archive_v238 as arch

ANCHOR='a'*64
COUNT=2307

def report(catalog=False):
    return {'integrity':{'complete':True,'expected':COUNT,'matched':COUNT,'manifest_sha256':ANCHOR},
            'runtime':dict.fromkeys(parser.RUNTIME_FLAGS,True)|{'python_version':'3.12.1'},
            'tasks':[{'task':k,'state':'passed'} for k in parser.TASKS[:3 if catalog else 2]],
            'smoke_passed':True,'next_pushover_step':'normal_sound_retest','physical_alarm_verified':False,
            'live_ebay_verified':False,'history':'PARTIAL','catalog_requested':catalog}

def raw(r):return json.dumps(r).encode()

def blocked(key):
    r=report();r['runtime'][key]=False;r['tasks']=[];r['smoke_passed']=False
    if key=='python_supported':r['runtime']['python_version']='3.9.9'
    return r

class V235(unittest.TestCase):
    def test_normal(self):self.assertEqual(parser.parse(raw(report())),report())
    def test_catalog(self):self.assertEqual(parser.parse(raw(report(True))),report(True))
    def test_duplicate(self):self.assertRaises(ValueError,parser.parse,b'{"state":"local_error","state":"local_error","details_omitted":true}')
    def test_unknown_or_secret(self):
        r=report();r['runtime']['user_key']='secret';self.assertRaises(ValueError,parser.parse,raw(r))
    def test_no_live_claim(self):
        for k in ('physical_alarm_verified','live_ebay_verified'):
            r=report();r[k]=True;self.assertRaises(ValueError,parser.parse,raw(r))
    def test_counts(self):
        for n in (False,-1,COUNT-1,COUNT+1):
            r=report();r['integrity']['matched']=n;self.assertRaises(ValueError,parser.parse,raw(r))
    def test_order_and_truncation(self):
        for tasks in ([{'task':'ebay','state':'passed'}],report()['tasks'][:1],[],list(reversed(report()['tasks']))):
            r=report();r['tasks']=tasks;self.assertRaises(ValueError,parser.parse,raw(r))
    def test_after_failure(self):
        r=report();r['tasks'][0]['state']='failed';r['smoke_passed']=False;self.assertRaises(ValueError,parser.parse,raw(r))
    def test_invalid_input(self):
        for x in (b'',b' '*8193,b'\xff',b'{}',b'['*2000,b'{"state":"local_error","details_omitted":1}'):
            self.assertRaises(ValueError,parser.parse,x)
    def test_valid_local_error(self):self.assertEqual(parser.parse(b'{"state":"local_error","details_omitted":true}')['state'],'local_error')
    def test_false_python_claim(self):
        r=report();r['runtime']['python_version']='3.9.2';self.assertRaises(ValueError,parser.parse,raw(r))

class V236(unittest.TestCase):
    def test_pass(self):self.assertEqual(diag.diagnose(raw(report()))['next'],'NORMAL_SOUND_RETEST')
    def test_runtime_failures(self):
        for k,code in [('python_supported','PYTHON_UNSUPPORTED'),('sqlite','SQLITE_UNAVAILABLE'),('tls_context','TLS_CONTEXT_FAILED')]:self.assertEqual(diag.diagnose(raw(blocked(k)))['primary'],code)
    def test_integrity(self):
        r=report();r['integrity']['complete']=False;r['tasks']=[];r['next_pushover_step']='verify_release';r['smoke_passed']=False;self.assertEqual(diag.diagnose(raw(r))['primary'],'RELEASE_INTEGRITY_INCOMPLETE')
    def test_task_failures(self):
        for idx in range(3):
            for state in ('failed','timeout'):
                r=report(True);r['tasks']=r['tasks'][:idx+1];r['tasks'][-1]['state']=state;r['smoke_passed']=False;self.assertEqual(diag.diagnose(raw(r))['primary'],parser.TASKS[idx].upper()+'_'+state.upper())
    def test_optional(self):
        r=report();r['runtime']['apple_silicon']=False;r['runtime']['swift_on_path']=False;d=diag.diagnose(raw(r));self.assertEqual(len(d['optional']),2);self.assertEqual(d['primary'],'OFFLINE_SMOKE_REPORTED_PASS')
    def test_local_error(self):self.assertEqual(diag.diagnose(b'{"state":"local_error","details_omitted":true}')['primary'],'LOCAL_ERROR')

class V237(unittest.TestCase):
    def test_binding(self):
        r=review.review(raw(report(True)),ANCHOR,COUNT);self.assertTrue(r['offline_pass_reported']);self.assertTrue(r['catalog_pass_reported']);self.assertTrue(r['apple_silicon_reported']);self.assertFalse(r['m1_native_verified']);self.assertFalse(r['physical_alarm_verified']);self.assertFalse(r['live_ebay_verified']);self.assertFalse(r['source_authenticated'])
    def test_wrong_release(self):
        for anchor,count in [('b'*64,COUNT),(ANCHOR,COUNT+1)]:
            r=review.review(raw(report()),anchor,count);self.assertEqual(r['diagnosis']['primary'],'WRONG_RELEASE');self.assertFalse(r['offline_pass_reported'])
    def test_missing_identity(self):self.assertEqual(review.review(b'{"state":"local_error","details_omitted":true}',ANCHOR,COUNT)['release_identity'],'unavailable')
    def test_canonical(self):
        r=report();self.assertEqual(review.review(raw(r),ANCHOR,COUNT)['report_sha256'],review.review(json.dumps(r,sort_keys=True,indent=2).encode(),ANCHOR,COUNT)['report_sha256'])
    def test_bad_anchor(self):self.assertRaises(ValueError,review.review,raw(report()),'a',COUNT)
    def test_no_catalog_claim(self):self.assertFalse(review.review(raw(report()),ANCHOR,COUNT)['catalog_pass_reported'])

class V238(unittest.TestCase):
    def setUp(self):self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.p=Path(self.tmp.name)
    def save(self,r=None):return arch.archive(raw(report() if r is None else r),ANCHOR,COUNT,self.p)
    def test_save_duplicate_private(self):
        self.assertEqual(self.save(),'saved');p=next(self.p.glob('*.json'));self.assertEqual(p.stat().st_mode&0o777,0o600);self.assertEqual(self.save(),'already_saved');self.assertEqual(len(list(self.p.iterdir())),1)
    def test_conflict(self):
        self.save();p=next(self.p.glob('*.json'));p.write_text('broken');self.assertRaises(ValueError,self.save);self.assertEqual(p.read_text(),'broken')
    def test_public_directory(self):self.p.chmod(0o755);self.assertRaises(ValueError,self.save)
    def test_wrong_release(self):
        r=report();r['integrity']['manifest_sha256']='b'*64;self.assertRaises(ValueError,self.save,r);self.assertEqual(list(self.p.iterdir()),[])
    def test_symlink(self):
        r=review.review(raw(report()),ANCHOR,COUNT);p=self.p/(r['report_sha256']+'.json');p.symlink_to('/dev/null');self.assertRaises(ValueError,self.save)
    def test_failed_report_saved(self):self.assertEqual(self.save(blocked('sqlite')),'saved')
    def test_no_write_to_release(self):self.assertRaises(ValueError,arch.archive,raw(report()),ANCHOR,COUNT,Path(__file__).parent)

class V239(unittest.TestCase):
    def run_cli(self,data,anchor=ANCHOR):
        return subprocess.run([sys.executable,'-B','-m','jarvis_hw.smoke_review_cli_v239','--expected-manifest',anchor,'--expected-count',str(COUNT)],input=data,capture_output=True,timeout=10)
    def test_pass(self):
        p=self.run_cli(raw(report()));self.assertEqual(p.returncode,0);self.assertTrue(json.loads(p.stdout)['offline_pass_reported'])
    def test_wrong(self):self.assertEqual(self.run_cli(raw(report()),'b'*64).returncode,1)
    def test_rejected_no_echo(self):
        p=self.run_cli(b'private-secret');self.assertEqual(p.returncode,2);self.assertNotIn(b'private-secret',p.stdout+p.stderr)
    def test_failed(self):self.assertEqual(self.run_cli(raw(blocked('sqlite'))).returncode,1)
    def test_oversized(self):self.assertEqual(self.run_cli(b' '*8193).returncode,2)
