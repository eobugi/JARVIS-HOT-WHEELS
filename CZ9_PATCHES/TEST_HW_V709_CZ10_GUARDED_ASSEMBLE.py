"""Integration tests with original archive bytes and temporary Linux repos/volume.
Pass --inputs DIR --guard FILE; no physical Mac tested. No production paths.
"""
import argparse
import contextlib
import hashlib
import importlib.util
import io
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

import HW_V709_CZ10_GUARDED_ASSEMBLE as a

def git(repo,*args):
    return subprocess.check_output(['git','-C',str(repo),*args],stderr=subprocess.STDOUT,text=True).strip()

def snapshot(root):
    return {p.relative_to(root).as_posix():hashlib.sha256(p.read_bytes()).hexdigest()
            for p in root.rglob('*') if p.is_file() and '.git' not in p.parts}

class Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.home_temp=tempfile.TemporaryDirectory(dir=str(Path.cwd()),prefix='CZ10_TEST_HOME_')
        cls.ssd_temp=tempfile.TemporaryDirectory(dir='/dev/shm',prefix='CZ10_TEST_SSD_')
        cls.addClassCleanup(cls.home_temp.cleanup); cls.addClassCleanup(cls.ssd_temp.cleanup)
        cls.home=Path(cls.home_temp.name); cls.mount=Path(cls.ssd_temp.name)
        cls.local=cls.home/'Downloads/JARVIS HOT WHEELS'
        cls.repo=cls.local/'REPO_HOT_WHEELS_PARTIAL'
        cls.ssd=cls.mount/'JOANNA/JARVIS HOT WHEELS'
        cls.root=cls.ssd/'JOANNA_GUARDED'; cls.root.mkdir(parents=True)
        cls.target=cls.root/a.PILOT
        cls.local.mkdir(parents=True)
        files={'HW_V705_ROBOCZA(1).zip': 'HW_V705_ROBOCZA.zip',
               'HW_V705_V709_ROBOCZY_PATCH(1).zip': 'HW_V705_V709_ROBOCZY_PATCH.zip',
               'JARVIS_V304_TEST_KOLEKCJI_51.zip': 'JARVIS_V304_TEST_KOLEKCJI_51.zip'}
        for src,dst in files.items(): shutil.copyfile(INPUTS/src,cls.local/dst)
        bundle=INPUTS/'HW_V709_CZ9_M1_BRAKUJACE.zip'
        assert a.sha(bundle.read_bytes())=='bd1698b7f981e88b0b132ebcb1bc649704ece472eccc977b9f9096e6525f8b06'
        with zipfile.ZipFile(bundle) as z:
            assert z.testzip() is None
            manifest=dict((n,h) for h,n in (l.split('  ',1) for l in z.read('MANIFEST.sha256').decode().splitlines()))
            assert set(manifest)==set(z.namelist())-{'MANIFEST.sha256'}
            for n,h in manifest.items():
                raw=z.read(n); assert a.sha(raw)==h
                p=cls.local/n
                if n in (a.ASSEMBLER,a.PREFLIGHT): p=cls.repo/'CZ9_PATCHES'/n
                p.parent.mkdir(parents=True,exist_ok=True); p.write_bytes(raw)
        git(cls.repo,'init','-b','main')
        git(cls.repo,'config','user.name','Linux fixture')
        git(cls.repo,'config','user.email','fixture@example.invalid')
        git(cls.repo,'add','CZ9_PATCHES')
        git(cls.repo,'commit','-m','synthetic HEAD with original source inputs')
        cls.head=git(cls.repo,'rev-parse','HEAD')
        subprocess.run(['git','clone','--bare',str(cls.repo),str(cls.ssd/'REPO_HOT_WHEELS_PARTIAL.git')],check=True,capture_output=True)
        cls.gm=a.pinned_module(GUARD,a.GUARD)
        # Separate real tmpfs device, simulated mount classification and smaller
        # reserve because this Linux environment has < 10 GiB on tmpfs.
        cls.gm.RESERVE_SSD=1024**2
        cls.guard=cls.gm.Guard(home=cls.home,mount=cls.mount,device='M4',mounted=lambda p:p==cls.mount)
        assert cls.mount.stat().st_dev!=cls.home.stat().st_dev
        cls.initial=snapshot(cls.local)

    def verify_refused(self, fn, msg=None):
        with self.assertRaises((a.Refusal,self.gm.Refusal,ValueError,OSError)) as error: fn()
        if msg:self.assertIn(msg,str(error.exception))

    def test_01_check_no_writes(self):
        r=a.run(self.guard,self.gm,self.head,False)
        self.assertEqual(r['files'],770);self.assertEqual(r['status'],'ready_read_only')
        self.assertFalse(self.target.exists());self.assertEqual(snapshot(self.local),self.initial)

    def test_02_wrong_device(self):
        with patch.object(self.guard,'device','M1'): self.verify_refused(lambda:a.run(self.guard,self.gm,self.head,True),'M4 only')
        self.assertFalse(self.target.exists())

    def test_03_disconnected(self):
        with patch.object(self.guard,'mounted',lambda p:False): self.verify_refused(lambda:a.run(self.guard,self.gm,self.head,True),'SSD')
        self.assertFalse(self.target.exists())

    def test_04_wrong_head(self):
        self.verify_refused(lambda:a.run(self.guard,self.gm,'0'*40,True),'HEAD')
        self.assertFalse(self.target.exists())

    def test_05_dirty_head(self):
        p=self.repo/'dirty.txt';p.write_text('fixture')
        try:self.verify_refused(lambda:a.run(self.guard,self.gm,self.head,True),'nieczyste')
        finally:p.unlink()
        self.assertFalse(self.target.exists())

    def test_06_low_space(self):
        with patch.object(self.guard,'free',lambda p:1):self.verify_refused(lambda:a.run(self.guard,self.gm,self.head,True),'miejsca')
        self.assertFalse(self.target.exists())

    def test_07_integrity(self):
        p=self.local/'HW_V705_ROBOCZA.zip';raw=p.read_bytes()
        try:
            p.write_bytes(raw+b'x');self.verify_refused(lambda:a.run(self.guard,self.gm,self.head,True),'SHA256')
        finally:p.write_bytes(raw)
        self.assertFalse(self.target.exists())

    def test_08_wrong_destination(self):
        with self.assertRaises(a.Refusal):
            with a.ProtectedOutput(self.guard,self.local,self.local/a.PILOT,self.head,self.gm.RESERVE_SSD):pass
        self.assertFalse((self.local/a.PILOT).exists())

    def test_09_case_collision(self):
        p=a.Plan();p.add('foo/A',b'1')
        self.verify_refused(lambda:p.add('FOO/b',b'2'),'collision')

    def test_10_traversal(self):
        self.verify_refused(lambda:a.Plan().add('../x',b'x'),'Unsafe')

    def test_11_patch_modification_refused(self):
        with self.assertRaises(a.Refusal):list(a.additions(b'diff --git a/x b/x\nold mode 100644\n'))

    def test_12_root_symlink(self):
        alt=self.ssd/'moved'
        self.root.rename(alt);self.root.symlink_to(alt)
        try:self.verify_refused(lambda:a.run(self.guard,self.gm,self.head,True),'Symlink')
        finally:self.root.unlink();alt.rename(self.root)
        self.assertFalse(self.target.exists())

    def test_13_existing_destination(self):
        self.target.mkdir(); sentinel=self.target/'existing';sentinel.write_bytes(b'old')
        try:
            self.verify_refused(lambda:a.run(self.guard,self.gm,self.head,True),'already exists')
            self.assertEqual(sentinel.read_bytes(),b'old')
        finally:sentinel.unlink();self.target.rmdir()

    def test_14_mount_lost_during_write(self):
        with a.ProtectedOutput(self.guard,self.root,self.target,self.head,self.gm.RESERVE_SSD) as out:
            out.put('first',b'old')
            with patch.object(self.guard,'mounted',lambda p:False):
                self.verify_refused(lambda:out.put('second',b'new'),'SSD')
        self.assertEqual((self.target/'first').read_bytes(),b'old')
        self.assertFalse((self.target/'second').exists())
        self.assertFalse((self.target/'ASSEMBLY_PASS.txt').exists())
        # Test fixture only.
        shutil.rmtree(self.target)

    def test_15_file_collision(self):
        with a.ProtectedOutput(self.guard,self.root,self.target,self.head,self.gm.RESERVE_SSD) as out:
            out.put('x',b'old')
            self.verify_refused(lambda:out.put('x',b'new'))
            self.assertEqual((self.target/'x').read_bytes(),b'old')
        shutil.rmtree(self.target)

    def test_16_anchored_source_module_tamper(self):
        p=self.repo/'CZ9_PATCHES'/a.PREFLIGHT;raw=p.read_bytes()
        try:
            p.write_bytes(raw+b'x');self.verify_refused(lambda:a.pinned_module(p,a.PREFLIGHT),'SHA256')
        finally:p.write_bytes(raw)

    def test_17_real_assembly(self):
        r=a.run(self.guard,self.gm,self.head,True)
        self.assertEqual(r['status'],'assembled_verified')
        self.assertEqual(r['readback_files'],770)
        self.assertTrue(r['preflight']['all_applied'])
        self.assertEqual(len(snapshot(self.target)),771)
        self.assertEqual(snapshot(self.local),self.initial)
        self.assertEqual(git(self.repo,'rev-parse','HEAD'),self.head)
        self.assertEqual(git(self.repo,'status','--porcelain'),'')
        print('REAL_INPUT_RESULT',r,flush=True)
        self.verify_refused(lambda:a.run(self.guard,self.gm,self.head,True),'already exists')

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--inputs',type=Path,required=True)
    parser.add_argument('--guard',type=Path,required=True)
    args=parser.parse_args()
    INPUTS=args.inputs.resolve();GUARD=args.guard.resolve()
    unittest.main(argv=[sys.argv[0]],verbosity=2)
