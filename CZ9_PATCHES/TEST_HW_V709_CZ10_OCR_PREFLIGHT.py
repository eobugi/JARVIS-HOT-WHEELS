"""Linux fixture tests. No physical M4, genuine Apple Vision or macOS sandbox."""
import argparse
import contextlib
import hashlib
import io
import json
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
import HW_V709_CZ10_OCR_PREFLIGHT as o
import HW_V709_CZ10_GUARDED_PREFLIGHT as base
import TEST_HW_V709_CZ10_GUARDED_ASSEMBLE as fixture

def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()

class Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        f=fixture.Tests;f.setUpClass();cls.addClassCleanup(f.doClassCleanups)
        r=fixture.a.run(f.guard,f.gm,f.head,True)
        assert r['status']=='assembled_verified'
        cls.f=f;cls.g=f.guard;cls.head=f.head;cls.initial=fixture.snapshot(f.target)
        cls.venv=f.root/'DEPENDENCIES_CZ10_V709/venv'
        cls.venv.mkdir(parents=True)
    def setUp(self):
        self.root=self.f.root/'OCR_CZ10_V709'
        self.prefix=self.root/'tesseract_env'
        self.tess=self.prefix/'bin/tesseract'
        self.eng=self.prefix/'share/tessdata/eng.traineddata'
        self.tess.parent.mkdir(parents=True);self.eng.parent.mkdir(parents=True)
        self.tess.write_bytes(b'fixture executable');self.tess.chmod(0o700)
        self.eng.write_bytes(b'fixture eng model')
        self.mamba=self.root/'micromamba';self.mamba.write_bytes(b'fixture mamba')
        self.receipt=self.root/'OCR_RECEIPT.json'
        self.data=dict(status='ocr_ssd_installed',head=self.head,system_install=False,
                       ocr_smoke='HOT WHEELS 123',tesseract=str(self.tess),
                       tessdata_prefix=str(self.eng.parent),micromamba_sha256=sha(self.mamba),
                       tesseract_sha256=sha(self.tess),eng_sha256=sha(self.eng),
                       packages=[{'name':'tesseract','version':'5.5.4'}])
        self.save()
        self.addCleanup(shutil.rmtree,self.root)
    def save(self):
        self.receipt.write_text(json.dumps(self.data));self.digest=sha(self.receipt)
    def check(self,digest=None):
        return o.validate_ocr(self.g,digest or self.digest,self.head)
    def refuse(self,fn):
        with self.assertRaises((o.Refusal,base.Refusal,self.f.gm.Refusal,OSError,ValueError)):fn()
    def execute(self,mode,side_effect):
        with patch.object(base,'require_venv'),patch.object(o.sys,'prefix',str(self.venv)),patch.object(base,'sandbox_run',side_effect=side_effect) as mock,contextlib.redirect_stdout(io.StringIO()) as out:
            rc=o.run(base,self.g,self.head,mode,self.digest,self.head)
            return rc,out.getvalue(),mock.call_count
    def test_receipt_ok_read_only(self):
        before=fixture.snapshot(self.root);a=self.check();b=self.check()
        self.assertEqual(a,b);self.assertEqual(before,fixture.snapshot(self.root))
        self.assertEqual(a['tesseract'],str(self.tess))
    def test_receipt_normalizes_accepted_smoke(self):
        self.data['ocr_smoke']='Hot  Wheels 123';self.save();self.check()
    def test_wrong_receipt_sha(self):self.refuse(lambda:self.check('0'*64))
    def test_wrong_receipt_head(self):
        self.data['head']='0'*40;self.save();self.refuse(self.check)
    def test_bad_version_or_system_install(self):
        self.data['packages'][0]['version']='5.0';self.save();self.refuse(self.check)
        self.data['packages'][0]['version']='5.5.4';self.data['system_install']=True;self.save();self.refuse(self.check)
    def test_unexpected_executable_path(self):
        self.data['tesseract']='/usr/bin/tesseract';self.save();self.refuse(self.check)
    def test_data_outside_prefix(self):
        self.data['tessdata_prefix']='/tmp';self.save();self.refuse(self.check)
    def test_binary_tamper(self):
        self.tess.write_bytes(b'bad');self.refuse(self.check)
    def test_model_tamper(self):
        self.eng.write_bytes(b'bad');self.refuse(self.check)
    def test_receipt_symlink(self):
        alt=self.root/'alt.json';self.receipt.rename(alt);self.receipt.symlink_to(alt)
        self.refuse(self.check)
    def test_escape_through_symlink(self):
        outside=self.root/'outside';outside.write_bytes(self.eng.read_bytes())
        self.eng.unlink();self.eng.symlink_to(outside)
        self.refuse(self.check)
    def test_inside_symlink(self):
        alt=self.tess.with_name('real-tess');self.tess.rename(alt);self.tess.symlink_to(alt)
        self.assertEqual(self.check()['files'][1][0],str(alt))
    def test_mount_or_device_refusal(self):
        with patch.object(self.g,'device','M1'):self.refuse(self.check)
        with patch.object(self.g,'mounted',lambda p:False):self.refuse(self.check)
    def test_base_code_pin(self):
        path=Path(base.__file__).absolute();self.assertEqual(sha(path),o.BASE_SHA)
        self.assertEqual(o.load(path,o.BASE_SHA).PRE_SHA,base.PRE_SHA)
        self.refuse(lambda:o.load(path,'0'*64))
    def test_scoped_environment(self):
        prior=base.child_env;ocr=self.check();target=self.root/'scratch'
        env=o.scoped_env(base,target,ocr)
        self.assertTrue(env['PATH'].startswith(str(self.tess.parent)+':'))
        self.assertEqual(env['TESSDATA_PREFIX'],str(self.eng.parent))
        self.assertNotIn('PYTHONPATH',env);self.assertIs(base.child_env,prior)
        self.assertNotIn('TESSDATA_PREFIX',base.child_env(target))
    def test_regression_pass_mock_transport(self):
        prior=base.child_env;calls=[]
        def fake(g,target,identity,args,timeout):
            calls.append(args[1])
            e=base.child_env(target)
            self.assertEqual(e['TESSDATA_PREFIX'],str(self.eng.parent))
            return 0
        rc,out,n=self.execute('regression',fake)
        self.assertEqual((rc,n),(0,3))
        self.assertEqual(calls,[base.SMOKE,o.LOOKUP,base.CHILD])
        self.assertIn('"full_regression_tested": true',out)
        self.assertIs(base.child_env,prior)
        self.assertEqual(fixture.snapshot(self.f.target),self.initial)
    def test_block_on_missing_receipt_before_scratch(self):
        self.receipt.unlink();before=set(self.f.root.iterdir())
        self.refuse(lambda:self.execute('regression',[0,0,0]))
        self.assertEqual(set(self.f.root.iterdir()),before)
    def test_sandbox_or_lookup_failure(self):
        for result in ([1],[0,1]):
            with patch.object(base,'require_venv'),patch.object(o.sys,'prefix',str(self.venv)),patch.object(base,'sandbox_run',side_effect=result) as mock,contextlib.redirect_stdout(io.StringIO()):
                self.refuse(lambda:o.run(base,self.g,self.head,'regression',self.digest,self.head))
                self.assertEqual(mock.call_count,len(result))
    def test_dependencies_still_missing(self):
        rc,out,n=self.execute('regression',[0,0,4])
        self.assertEqual((rc,n),(4,3));self.assertIn('dependencies_missing',out)
        self.assertIn('"full_regression_tested": false',out)
    def test_regression_failure_not_pass(self):
        rc,out,n=self.execute('regression',[0,0,1])
        self.assertEqual((rc,n),(1,3));self.assertIn('guarded_ocr_regression_failed',out)
        self.assertIn('"full_regression_tested": false',out)
    def test_change_during_run_blocks_success(self):
        prior=base.child_env
        def fake(g,target,identity,args,timeout):
            if args[1]==base.CHILD:self.eng.write_bytes(b'changed')
            return 0
        self.refuse(lambda:self.execute('regression',fake))
        self.assertIs(base.child_env,prior)
        self.assertEqual(fixture.snapshot(self.f.target),self.initial)
    def test_probe_never_claims_regression(self):
        rc,out,n=self.execute('probe',[0,0,0]);self.assertEqual((rc,n),(0,3))
        self.assertIn('guarded_ocr_probe_passed',out);self.assertIn('"full_regression_tested": false',out)
    def test_wrong_venv_stops(self):
        before=set(self.f.root.iterdir())
        with patch.object(base,'require_venv'),patch.object(o.sys,'prefix',str(self.f.root/'wrong')):
            self.refuse(lambda:o.run(base,self.g,self.head,'regression',self.digest,self.head))
        self.assertEqual(set(self.f.root.iterdir()),before)

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--inputs',type=Path,required=True);p.add_argument('--guard',type=Path,required=True)
    args=p.parse_args();fixture.INPUTS=args.inputs.resolve();fixture.GUARD=args.guard.resolve()
    unittest.main(argv=[sys.argv[0]],verbosity=2)
