#!/usr/bin/env python3
"""Read-only preflight for the CZ9 partial V709 pilot and R5/R6/R7 deltas.

Run from outside the pilot. No downloads, installs, patch applications or
production access. Use --probe only with the intended isolated interpreter.
The expected snapshot derives from the previously verified Linux pilot,
not a complete restoration of V704. No physical or field-performance claim.
"""
import argparse
import collections
import hashlib
import json
import os
import platform
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

APP = 'HOT_WHEELS_V104_PREVIEW'
# Count and digest of sorted [relative path, SHA256] pairs, excluding the
# dynamic assembly receipt, .DS_Store/AppleDouble metadata and R5-R7 additions.
# Baseline: the previously verified 764-file R4 pilot before R5-R7.
BASE = {
    'DOWODY_M1_V424': (8, 'cee3e3f487efa49616f2931f4e63ce9613aaa80008feb326e1b3b11c9c4646c0'),
    APP + '/README.md': (1, 'a0132f4c3ba576466b7e619d6e2da2862987ba086bcb980375791ba1050125e6'),
    APP + '/checkpoints': (1, 'e0713e03fd586fe8864e21ebd4c80a11e0c081305bc60e951b6117573b3faada'),
    APP + '/jarvis_hw': (411, 'e456f3e5b4604f5d80fb035ba23e7b268f2a4c7d3dfe9c8a762c3397256f6027'),
    APP + '/known_development.json': (1, '734c41261fdffbde22c129664705b8d7b161a8924cf4b1f114576fd414672738'),
    APP + '/real_v42': (11, '30e00c39c0e93dda970597ac1d3c943ea7a184467289cfc97b3ac48dd5899801'),
    APP + '/references454.json': (1, 'f91fda4090111b984385ba28f5018057bf3175fa952da7605b5874bbf31e0832'),
    APP + '/tests': (148, '31587989c037708123ac3fefb0385c54ee586dcdd0d5cb9897d09026aa8e7d95'),
    APP + '/tools': (3, '80e319bc6c178e4e0eba4d73773744061bc97762c7c369d0ce647ae6531f08a4'),
    'JARVIS_HOT_WHEELS_RESEARCH_V24_PREVIEW': (174, 'a2955f7f51390668be3d1141bd1d4cb865ee8a8167d9071592470ac6c6039f2c'),
    'KATALOGI': (2, '49258e298303006e86a958afda730ee501aeb10bc5dbb1ad5cf2a8b35fa41b87'),
    'PRZEKAZANIE_HW4_R3': (1, '0b3eace469bd00af4ac143f2592b518114cbf314ef71bc120c1e3fba47df8743'),
    'ZDJECIE_TESTOWE': (1, '5ae73c304c8c9b97efc10a67905a497c1e8f962bcb3124a34d5e87d425fb5bae'),
    'catalog_index.json': (1, '3d659c7ef1aff0e7baf01d491e0f228df3bf249e175fbceef34a533e31a782bc'),
}
# All three patches exclusively add two disjoint files each.
DELTAS = (
    ('R5', 'HW_V709_CZ9_CURATED_PHOTO_REVIEW_R5.patch',
     '65e0066daf7d2e735ebebf2f8fb2efbe7962caf769a6552a1a1ae868b538bfc1',
     {'jarvis_hw/curated_photo_review_v709.py': '6b59896231f81cd5c7cad3e527c2a4a4e6fa3fdf8d15625ce4fad9ecab2ea214',
      'tests/test_curated_photo_review_v709.py': '9303eec216e18572665f0a34e423ea36738edcd74f0a13e3ac93e59b9037d77c'}),
    ('R6', 'HW_V709_CZ9_COLLECTION_HOLDOUT_R6.patch',
     '09de743df8e241fcbb9d2aacdc09f030c77dedc957d9059bc6730ff3439ec47f',
     {'jarvis_hw/collection_holdout_v709.py': '7b5e2aa7ea7f9b315dff51e4eae201116c5654f49f982e30a5e6781da9fabb09',
      'tests/test_collection_holdout_v709.py': '97b0c16f24f031e0ca83259a0ce4829581a897f62fea6c8478651612345bfd20'}),
    ('R7', 'HW_V709_CZ9_COLLECTION_COHORT_R7.patch',
     'fdc49e3d300a3974fc7b9467c122e3a63cd057fb1232dd6b5ab1ccf6b7c0405e',
     {'tools/collection_cohort_v709.py': '558c29931faa7337c560081e46bd7b64b052a3de813cb89d012a3f1cb28f9f53',
      'tests/test_collection_cohort_v709.py': 'dcb71d0f94acd419e5d1e771863815161deba1100f591a549883977aeccaf3bb'}),
)
MARKER = 'ASSEMBLY_PASS.txt'
MARKER_PREFIX = b'CZ9 V709 - PARTIAL, pilot izolowany\n'
TEST_MODULES = (
    'test_photo_recognition_v705', 'test_photo_retry_v709',
    'test_photo_visual_v709', 'test_photo_body_v709',
    'test_reference_curation_v709', 'test_curated_photo_review_v709',
    'test_collection_holdout_v709', 'test_collection_cohort_v709',
    'test_fandom_batch_v709', 'test_fandom_overload_v709',
)
# The assembler deliberately does not copy the separate Commons launcher.
# This historical test was already executed in the original Commons pilot;
# never count it as run by this tool or silently skip any other test.
EXCLUDED_TEST = 'test_fandom_overload_v709.Overload.test_launcher_preserves_report_and_deferred_exit'
EXPECTED_REGRESSIONS = 135
DEPS = ('PIL', 'numpy', 'scipy', 'cv2', 'rapidfuzz')


def digest(path):
    if not stat.S_ISREG(path.lstat().st_mode):
        raise ValueError(f'Not a regular file: {path}')
    h = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def group_digest(rows):
    return len(rows), hashlib.sha256(json.dumps(sorted(rows), separators=(',', ':'),
                                                 ensure_ascii=True).encode()).hexdigest()


def plain_directory(path):
    path = Path(os.path.abspath(path))
    for p in (path, *path.parents):
        if not stat.S_ISDIR(p.lstat().st_mode):
            raise ValueError(f'Not a real directory: {p}')
    return path


def snapshot(pilot, deltas=DELTAS):
    """No executable imports, writes or symlink traversal in the pilot."""
    root = plain_directory(pilot)
    if not root.name.startswith('PILOT_CZ9_V709_'):
        raise ValueError('Explicit isolated PILOT_CZ9_V709_* directory required')
    marker = root / MARKER
    if not stat.S_ISREG(marker.lstat().st_mode) or not marker.read_bytes().startswith(MARKER_PREFIX):
        raise ValueError('Assembly receipt missing or invalid')
    special = {APP + '/' + rel for _, _, _, files in deltas for rel in files}
    groups, additions, seen = collections.defaultdict(list), {}, set()
    directories, file_parents = set(), set()
    for folder, dirs, names in os.walk(root, followlinks=False, onerror=lambda e: (_ for _ in ()).throw(e)):
        for name in sorted(dirs + names):
            file = Path(folder) / name
            kind = file.lstat().st_mode
            rel = file.relative_to(root).as_posix()
            lower = rel.casefold()
            if lower in seen:
                raise ValueError(f'Case-insensitive path collision: {rel}')
            seen.add(lower)
            if stat.S_ISDIR(kind):
                directories.add(rel)
                if rel in special or name.startswith('.') or name == '__pycache__':
                    raise ValueError(f'Unexpected directory in clean pilot: {rel}')
                continue
            if not stat.S_ISREG(kind):
                raise ValueError(f'Symlink or special file prohibited: {rel}')
            if rel == MARKER or name == '.DS_Store' or name.startswith('._'):
                continue
            file_parents.update(parent.as_posix() for parent in Path(rel).parents if parent != Path('.'))
            h = digest(file)
            if rel in special:
                additions[rel] = h
            else:
                parts = rel.split('/')
                group = '/'.join(parts[:2]) if parts[0] == APP else parts[0]
                groups[group].append([rel, h])
    # Empty/unaccounted directories can hide a conflicting delta destination.
    if directories - file_parents:
        raise ValueError('Unexpected empty directory: ' + ', '.join(sorted(directories - file_parents)))
    return {k: group_digest(v) for k, v in groups.items()}, additions


def inspect(pilot, patch_dir, baseline=BASE, deltas=DELTAS):
    groups, additions = snapshot(pilot, deltas)
    changes = sorted(k for k in set(groups) | set(baseline) if groups.get(k) != baseline.get(k))
    if changes:
        raise ValueError('Baseline mismatch: ' + ', '.join(changes))
    patch_dir = plain_directory(patch_dir)
    states, pending, missing_seen = {}, [], False
    for stage, name, expected, files in deltas:
        if digest(patch_dir / name) != expected:
            raise ValueError(f'Patch SHA256 mismatch: {name}')
        actual = {k: additions.get(APP + '/' + k) for k in files}
        if all(v is None for v in actual.values()):
            states[stage] = 'pending'
            pending.append(name)
            missing_seen = True
        elif actual == files:
            if missing_seen:
                raise ValueError(f'Out-of-order installation: {stage}')
            states[stage] = 'applied'
        else:
            raise ValueError(f'Partial or modified installation: {stage}')
    return dict(baseline_files=sum(n for n, _ in baseline.values()),
                baseline_groups=len(baseline), patch_sha256_verified=len(deltas),
                stages=states, pending=pending, all_applied=not pending,
                modified_pilot=False, native_vision_tested=False,
                field_accuracy_measured=False)


def test_plan(pilot):
    root = Path(pilot).absolute()
    return dict(working_directory=str(root / APP),
                environment={'HW_V705_EVIDENCE': str(root / 'DOWODY_M1_V424'),
                             'HW_V705_PHOTO': str(root / 'ZDJECIE_TESTOWE/collection_01.webp'),
                             'HW_CURATION_INDEX': str(root / 'catalog_index.json'),
                             'HW_FANDOM_INDEX': str(root / 'catalog_index.json')},
                ordered_regression_modules=list(TEST_MODULES),
                expected_unique_tests=EXPECTED_REGRESSIONS,
                imported_r5_regressions_deduplicated=True,
                excluded_historical_test=EXCLUDED_TEST,
                exclusion_reason='Separate original Commons launcher absent from assembled pilot',
                next_gate='Native Apple Vision on Darwin arm64, then genuinely new reference bank and blind R6/R7 sessions',
                no_production=True)


def probe():
    """Probe the isolated interpreter; no imports from the pilot directory."""
    if sys.prefix == sys.base_prefix:
        raise ValueError('Use the explicit isolated virtual environment interpreter')
    if not sys.flags.isolated or not sys.dont_write_bytecode:
        raise ValueError('Run this tool using the isolated venv python -I -B')
    code = ('import importlib,json,sys\nr={}\nfor n in sys.argv[1:]:\n'
            ' try:\n  m=importlib.import_module(n);r[n]={"ok":True,"version":str(getattr(m,"__version__","unknown"))}\n'
            ' except Exception as e:\n  r[n]={"ok":False,"error":type(e).__name__+": "+str(e)}\n'
            'print(json.dumps(r))')
    with tempfile.TemporaryDirectory(prefix='hw_v709_probe_') as td:
        r = subprocess.run([sys.executable, '-I', '-B', '-c', code, *DEPS],
                           cwd=td, text=True, capture_output=True, timeout=60, check=True)
        modules = json.loads(r.stdout)
        tess = shutil.which('tesseract')
        tesseract = False
        if tess:
            try:
                tesseract = subprocess.run([tess, '--version'], cwd=td, capture_output=True,
                                            timeout=15).returncode == 0
            except (OSError, subprocess.TimeoutExpired):
                pass
    native_platform = platform.system() == 'Darwin' and platform.machine() == 'arm64'
    swift_present = native_platform and os.access('/usr/bin/swift', os.X_OK)
    return dict(python=sys.version.split()[0], isolated_venv=True, modules=modules,
                tesseract_executable_verified=tesseract, native_platform=native_platform,
                swift_launcher_present=swift_present,
                dependencies_ready=all(x['ok'] for x in modules.values()) and tesseract,
                native_vision_tested=False)


# One test process, all named suites in order. Any skip or loader error is a FAIL.
# Run in a child with explicit test path (not inherited PYTHONPATH).
RUNNER = r'''
import sys,unittest
from pathlib import Path
app=Path.cwd()
sys.path[:0]=[str(app),str(app/'tests')]
mode,exclude,expected=sys.argv[1:4]; modules=sys.argv[4:]
loader=unittest.TestLoader()
def flatten(s):
    for t in s:
        if isinstance(t, unittest.TestSuite): yield from flatten(t)
        else: yield t
unique={}
for name in modules:
    for t in flatten(loader.loadTestsFromName(name)):
        ident=t.id()
        if not ident.startswith(name+'.'):
            # Imported suites may only duplicate a previously selected test.
            # R6 imports the R5 replay class; run its six tests once.
            if ident not in unique:
                print("FAIL: unplanned imported test",ident,file=sys.stderr);sys.exit(2)
            continue
        if ident in unique:
            print("FAIL: duplicate test",ident,file=sys.stderr);sys.exit(2)
        unique[ident]=t
if loader.errors or exclude not in unique or len(unique)-1!=int(expected):
    print("FAIL: invalid test selection",len(unique),loader.errors,file=sys.stderr)
    sys.exit(2)
suite=unittest.TestSuite(t for ident,t in unique.items() if ident!=exclude)
print("EXCLUDED (separate launcher):",exclude,flush=True)
if mode=="list":
    print("DISCOVERY PASS:",len(unique)-1,"unique tests; not executed",flush=True);sys.exit(0)
if mode!="run":sys.exit(2)
result=unittest.TextTestRunner(verbosity=2).run(suite)
print("REGRESSION",result.testsRun,"tests;",len(result.skipped),"skipped",flush=True)
sys.exit(0 if result.wasSuccessful() and not result.skipped else 1)
'''


def regressions(pilot, plan):
    env = {k: v for k, v in os.environ.items()
           if k not in ('PYTHONPATH', 'PYTHONHOME') and not k.startswith('HW_')}
    env.update(plan['environment'])
    with tempfile.TemporaryDirectory(prefix='hw_v709_tests_') as td:
        env.update(HOME=td, TMPDIR=td, PYTHONDONTWRITEBYTECODE='1')
        r = subprocess.run([sys.executable, '-I', '-B', '-c', RUNNER,
                            'run', EXCLUDED_TEST, str(EXPECTED_REGRESSIONS), *TEST_MODULES], cwd=Path(pilot).absolute()/APP,
                           env=env, timeout=900)
    return r.returncode


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--pilot', type=Path)
    p.add_argument('--patches', type=Path)
    p.add_argument('--probe', action='store_true', help='explicitly probe current isolated venv')
    p.add_argument('--regression', action='store_true', help='run targeted tests only after R7 and dependencies pass')
    p.add_argument('--self-test', action='store_true')
    a = p.parse_args(argv)
    if a.self_test:
        if a.pilot or a.patches or a.probe or a.regression:
            p.error('--self-test is standalone')
        return 0 if unittest.TextTestRunner(verbosity=2).run(
            unittest.defaultTestLoader.loadTestsFromTestCase(SelfTest)).wasSuccessful() else 1
    if a.pilot is None or a.patches is None:
        p.error('--pilot and --patches required')
    try:
        result = inspect(a.pilot, a.patches)
        plan = test_plan(a.pilot)
        print(json.dumps(dict(preflight=result, test_plan=plan), indent=2), flush=True)
        if not result['all_applied']:
            return 3  # Valid prefix, pending updates, no testing allowed.
        if a.probe or a.regression:
            ready = probe()
            print(json.dumps(dict(environment=ready), indent=2), flush=True)
            if not ready['dependencies_ready']:
                return 4
        if a.regression:
            rc = regressions(a.pilot, plan)
            # Verify the exact same bytes after testing, without allowing writes.
            if inspect(a.pilot, a.patches) != result:
                raise ValueError('Pilot changed during regression tests')
            return rc
        return 0
    except (OSError, ValueError, subprocess.SubprocessError) as e:
        print(f'FAIL: {e}', file=sys.stderr, flush=True)
        return 2


class SelfTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name).resolve()
        self.pilot = root/'PILOT_CZ9_V709_fixture'
        self.pilot.mkdir()
        (self.pilot/MARKER).write_bytes(MARKER_PREFIX)
        self.patches = root/'patches'
        self.patches.mkdir()
        self.put(APP+'/jarvis_hw/base.py', b'base')
        self.spec = []
        for n in (5, 6, 7):
            name = f'R{n}.patch'
            patch = self.patches/name
            patch.write_bytes(name.encode())
            self.spec.append((f'R{n}', name, digest(patch),
                              {f'jarvis_hw/r{n}.py': hashlib.sha256(str(n).encode()).hexdigest(),
                               f'tests/r{n}.py': hashlib.sha256(str(n).encode()).hexdigest()}))
        self.base, _ = snapshot(self.pilot, self.spec)

    def put(self, rel, raw):
        p = self.pilot/rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(raw)

    def apply_fixture(self, n):
        for rel in self.spec[n-5][3]:
            self.put(APP+'/'+rel, str(n).encode())

    def check(self):
        return inspect(self.pilot, self.patches, self.base, self.spec)

    def test_complete_prefixes(self):
        self.assertEqual(len(self.check()['pending']), 3)
        for n in (5, 6, 7):
            self.apply_fixture(n)
            self.assertEqual(len(self.check()['pending']), 7-n)
        self.assertTrue(self.check()['all_applied'])

    def test_modified_base(self):
        self.put(APP+'/jarvis_hw/base.py', b'changed')
        with self.assertRaisesRegex(ValueError, 'Baseline mismatch'):
            self.check()

    def test_extra_file(self):
        self.put(APP+'/jarvis_hw/unexpected.py', b'extra')
        with self.assertRaisesRegex(ValueError, 'Baseline mismatch'):
            self.check()

    def test_mismatch_and_absent_patches(self):
        (self.patches/'R6.patch').write_bytes(b'wrong')
        with self.assertRaisesRegex(ValueError, 'Patch SHA256 mismatch'):
            self.check()
        (self.patches/'R6.patch').unlink()
        with self.assertRaises(FileNotFoundError):
            self.check()

    def test_out_of_order(self):
        self.apply_fixture(6)
        with self.assertRaisesRegex(ValueError, 'Out-of-order'):
            self.check()

    def test_partial_and_changed_additions(self):
        self.put(APP+'/jarvis_hw/r5.py', b'5')
        with self.assertRaisesRegex(ValueError, 'Partial'):
            self.check()
        self.apply_fixture(5)
        self.put(APP+'/tests/r5.py', b'bad')
        with self.assertRaisesRegex(ValueError, 'modified'):
            self.check()

    def test_symlink_and_metadata(self):
        self.put('.DS_Store', b'metadata')
        self.assertEqual(self.check()['baseline_files'], 1)
        (self.pilot/APP/'outside').symlink_to(self.patches, target_is_directory=True)
        with self.assertRaisesRegex(ValueError, 'Symlink'):
            self.check()

    def test_directory_collision(self):
        (self.pilot/APP/'jarvis_hw/r5.py').mkdir()
        with self.assertRaisesRegex(ValueError, 'Unexpected directory'):
            self.check()

    def test_runner_strict_selection_and_skips(self):
        app = self.pilot/APP
        tests = app/'tests'
        tests.mkdir(exist_ok=True)
        mod = tests/'test_fixture.py'
        mod.write_text('import unittest\nclass Fixture(unittest.TestCase):\n'
                       ' def test_excluded(self):self.fail("outside scope")\n'
                       ' def test_run(self):self.assertTrue(True)\n')
        args = [sys.executable, '-I', '-B', '-c', RUNNER,
                'run', 'test_fixture.Fixture.test_excluded', '1', 'test_fixture']
        def execute():
            return subprocess.run(args,cwd=app,capture_output=True,text=True,timeout=10)
        good=execute()
        self.assertEqual(good.returncode,0,good.stderr)
        self.assertIn('REGRESSION 1 tests; 0 skipped',good.stdout)
        mod.write_text(mod.read_text().replace('self.assertTrue(True)','self.skipTest("missing")'))
        bad=execute()
        self.assertEqual(bad.returncode,1)
        self.assertIn('REGRESSION 1 tests; 1 skipped',bad.stdout)
        args[-3]='test_fixture.Fixture.not_present'
        self.assertEqual(execute().returncode,2)

    def test_runner_deduplicates_imported(self):
        app = self.pilot/APP
        tests = app/'tests'
        tests.mkdir(exist_ok=True)
        (tests/'test_a.py').write_text('import unittest\nclass A(unittest.TestCase):\n'
                                       ' def test_excluded(self):self.fail("outside scope")\n'
                                       ' def test_once(self):pass\n')
        (tests/'test_b.py').write_text('from test_a import A\nimport unittest\n'
                                       'class B(unittest.TestCase):\n def test_other(self):pass\n')
        args=[sys.executable,'-I','-B','-c',RUNNER,'run','test_a.A.test_excluded','2']
        good=subprocess.run([*args,'test_a','test_b'],cwd=app,capture_output=True,text=True,timeout=10)
        self.assertEqual(good.returncode,0,good.stderr)
        self.assertIn('REGRESSION 2 tests; 0 skipped',good.stdout)
        bad=subprocess.run([*args,'test_b','test_a'],cwd=app,capture_output=True,text=True,timeout=10)
        self.assertEqual(bad.returncode,2)

    def test_plan_paths(self):
        plan = test_plan(self.pilot)
        self.assertEqual(plan['environment']['HW_CURATION_INDEX'], str(self.pilot/'catalog_index.json'))
        self.assertIn('test_collection_cohort_v709', plan['ordered_regression_modules'])
        self.assertEqual(plan['excluded_historical_test'], EXCLUDED_TEST)


if __name__ == '__main__':
    raise SystemExit(main())
