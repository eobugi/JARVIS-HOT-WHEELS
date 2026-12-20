"""Linux integration tests; real archived pilot bytes, real temp Git and tmpfs.
macOS sandbox and physical M4 are not tested here.
Run with: python -B TEST_...py --inputs DIR --guard FILE
Requires prior assembler and its test module alongside this file.
"""
import argparse
import contextlib
import io
import json
import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
import HW_V709_CZ10_GUARDED_PREFLIGHT as p
import TEST_HW_V709_CZ10_GUARDED_ASSEMBLE as fixture

class Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        f=fixture.Tests
        f.setUpClass()
        cls.addClassCleanup(f.doClassCleanups)
        cls.f=f
        # Test fixture only, reuses exact known input set; no physical user files.
        r=fixture.a.run(f.guard,f.gm,f.head,True)
        assert r['status']=='assembled_verified'
        cls.g=f.guard;cls.head=f.head;cls.target=f.target;cls.root=f.root
        cls.initial=fixture.snapshot(f.target)
    def inspect(self,head=None):
        return p.inspect(self.g,head or self.head,self.head)
    def run_mode(self,mode):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            rc=p.run(self.g,self.head,mode,self.head)
        return rc,out.getvalue()
    def assert_refused(self,fn):
        with self.assertRaises((p.Refusal,self.f.gm.Refusal,ValueError,OSError,subprocess.CalledProcessError)): fn()
    def test_01_real_check_read_only(self):
        before=set(self.root.iterdir())
        rc,out=self.run_mode('check')
        self.assertEqual(rc,0)
        data=json.loads(out)
        self.assertEqual(data['status'],'guarded_preflight_verified')
        self.assertEqual(data['preflight']['baseline_files'],764)
        self.assertEqual(data['test_plan']['expected_unique_tests'],135)
        self.assertEqual(set(self.root.iterdir()),before)
        self.assertEqual(fixture.snapshot(self.target),self.initial)
    def test_02_wrong_device(self):
        with patch.object(self.g,'device','M1'): self.assert_refused(self.inspect)
    def test_03_disconnected(self):
        with patch.object(self.g,'mounted',lambda _:False): self.assert_refused(self.inspect)
    def test_04_wrong_head(self): self.assert_refused(lambda:self.inspect('0'*40))
    def test_05_dirty_git(self):
        f=self.f.repo/'extra.txt';f.write_text('fixture')
        try:self.assert_refused(self.inspect)
        finally:f.unlink()
    def test_06_preflight_tamper(self):
        f=self.f.repo/'CZ9_PATCHES'/p.PRE
        raw=f.read_bytes();f.write_bytes(raw+b'x')
        try:self.assert_refused(lambda:p.pinned(f,p.PRE_SHA));self.assert_refused(self.inspect)
        finally:f.write_bytes(raw)
    def test_07_payload_change(self):
        f=self.target/'catalog_index.json';raw=f.read_bytes();f.write_bytes(raw+b'x')
        try:self.assert_refused(self.inspect)
        finally:f.write_bytes(raw)
    def test_08_marker_invalid(self):
        f=self.target/'ASSEMBLY_PASS.txt';raw=f.read_bytes();f.write_bytes(b'fake')
        try:self.assert_refused(self.inspect)
        finally:f.write_bytes(raw)
    def test_09_symlink_pilot(self):
        alt=self.root/'fixture_moved';self.target.rename(alt);self.target.symlink_to(alt)
        try:self.assert_refused(self.inspect)
        finally:self.target.unlink();alt.rename(self.target)
    def test_10_space_refusal_no_scratch(self):
        before=set(self.root.iterdir())
        with patch.object(self.g,'free',lambda _:0): self.assert_refused(lambda:p.make_scratch(self.g,self.head,self.head))
        self.assertEqual(set(self.root.iterdir()),before)
    def test_11_unique_scratch_guarded(self):
        a,x=p.make_scratch(self.g,self.head,self.head);b,y=p.make_scratch(self.g,self.head,self.head)
        self.assertNotEqual(a,b);self.assertEqual(a.parent,self.root)
        p.live(self.g,a,x);p.live(self.g,b,y)
        with patch.object(self.g,'mounted',lambda _:False):self.assert_refused(lambda:p.live(self.g,a,x))
    def test_12_probe_refuses_unisolated(self):
        before=set(self.root.iterdir())
        self.assert_refused(lambda:self.run_mode('probe'))
        self.assertEqual(set(self.root.iterdir()),before)
    def test_13_smoke_failure_blocks_regression(self):
        with patch.object(p,'require_venv'),patch.object(p,'sandbox_run',return_value=1) as mock:
            self.assert_refused(lambda:self.run_mode('regression'))
            self.assertEqual(mock.call_count,1)
    def test_14_missing_dependencies_report(self):
        with patch.object(p,'require_venv'),patch.object(p,'sandbox_run',side_effect=[0,4]) as mock:
            rc,out=self.run_mode('probe')
            self.assertEqual(rc,4);self.assertIn('dependencies_missing',out)
            self.assertNotIn('"full_regression_tested": true',out)
            self.assertEqual(mock.call_count,2)
    def test_15_postcheck_detects_receipt_change(self):
        f=self.target/'ASSEMBLY_PASS.txt';raw=f.read_bytes()
        def fake(*args,**kw):
            if args[3][1]==p.CHILD:f.write_bytes(raw+b'changed')
            return 0
        try:
            with patch.object(p,'require_venv'),patch.object(p,'sandbox_run',side_effect=fake):
                self.assert_refused(lambda:self.run_mode('regression'))
        finally:f.write_bytes(raw)
    def test_16_profile_and_env(self):
        s=self.root/'test scratch'
        prof=p.sandbox_profile(s)
        self.assertIn('(deny network*)',prof);self.assertIn('(deny file-write*)',prof)
        self.assertIn(json.dumps(str(s),ensure_ascii=False),prof)
        env=p.child_env(s)
        self.assertEqual(env['HOME'],str(s));self.assertEqual(env['TMPDIR'],str(s))
        self.assertNotIn('PYTHONPATH',env);self.assertNotIn('HW_CURATION_INDEX',env)
    def test_17_smoke_rejects_unrestricted_process(self):
        s,_=p.make_scratch(self.g,self.head,self.head)
        r=subprocess.run([sys.executable,'-I','-B','-c',p.SMOKE,str(s),str(self.target/'ASSEMBLY_PASS.txt')],capture_output=True,text=True)
        self.assertNotEqual(r.returncode,0)
        self.assertIn('Sandbox did not deny restricted operation',r.stderr)
        self.assertEqual(fixture.snapshot(self.target),self.initial)
    def test_18_real_original_selftests(self):
        _,raw=self.inspect()
        mod=p.module(raw,self.f.repo/'CZ9_PATCHES'/p.PRE)
        # Original unit tests are tested in the Linux fixture temp directory.
        import tempfile
        old=tempfile.tempdir
        try:
            tempfile.tempdir=str(self.root)
            result=unittest.TextTestRunner(stream=io.StringIO()).run(unittest.defaultTestLoader.loadTestsFromTestCase(mod.SelfTest))
        finally: tempfile.tempdir=old
        self.assertTrue(result.wasSuccessful());self.assertEqual(result.testsRun,11)
    def test_19_same_pilot_after_suite(self):
        self.assertEqual(fixture.snapshot(self.target),self.initial)

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--inputs',type=Path,required=True)
    parser.add_argument('--guard',type=Path,required=True)
    args=parser.parse_args()
    fixture.INPUTS=args.inputs.resolve();fixture.GUARD=args.guard.resolve()
    unittest.main(argv=[sys.argv[0]],verbosity=2)
