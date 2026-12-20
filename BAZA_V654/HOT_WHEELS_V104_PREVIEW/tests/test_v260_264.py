import json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from regression_matrix_v260 import validate_groups,GROUPS
from regression_guard_v261 import checked_suite,output_dir
from regression_result_v258 import classify
from regression_coverage_v263 import summarize
import regression_batch_v264 as batch

class Base(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.p=Path(self.temp.name)
    def report(self,n=2):
        return dict(ran=n,expected=n,failures=0,errors=0,skipped=0,expected_failures=0,unexpected_successes=0)

class V260(Base):
    def test_inventory(self):self.assertEqual(len(validate_groups(GROUPS)),23)
    def test_duplicate_module(self):
        with self.assertRaises(ValueError):validate_groups({'a':('test_x',1),'b':('test_x',1)})
    def test_invalid_count(self):
        with self.assertRaises(ValueError):validate_groups({'a':('test_x',True)})

class V261(Base):
    def test_discovery_mismatch(self):
        with self.assertRaises(ValueError):checked_suite('test_v260_264.V260',4)
    def test_loader_error(self):
        with self.assertRaises(ValueError):checked_suite('unavailable_test_module_264',1)
    def test_output_guard(self):
        with self.assertRaises(ValueError):output_dir(self.p/'release'/'out',self.p/'release'/'app',10)
        with self.assertRaises(ValueError):output_dir(self.p/'out',self.p/'release'/'app',0)
        self.assertFalse((self.p/'out').exists())
    def test_symlink_alias(self):
        alias=self.p/'alias';alias.symlink_to(self.p)
        self.assertEqual(output_dir(alias/'out',self.p/'release'/'app',10),self.p.resolve()/'out')
        with self.assertRaises(ValueError):output_dir(alias,self.p/'release'/'app',10)

class V262(Base):
    def test_duplicate_json(self):
        p=self.p/'r';p.write_text(json.dumps(self.report())[:-1]+',"failures":1}')
        self.assertEqual(classify(dict(state='exited',returncode=0),p,2)['state'],'incomplete')
    def test_invalid_rc(self):
        p=self.p/'r';p.write_text(json.dumps(self.report()))
        self.assertEqual(classify(dict(state='exited',returncode=False),p,2)['state'],'incomplete')
    def test_good_result(self):
        p=self.p/'r';p.write_text(json.dumps(self.report()))
        self.assertEqual(classify(dict(state='exited',returncode=0),p,2)['state'],'passed')

class V263(Base):
    inv={'a':('test_a',2),'b':('test_b',3)}
    def test_missing(self):
        r=summarize(self.inv,['a','b'],{'a':dict(group='a',result=dict(state='passed',**self.report()),process=dict(state='exited',returncode=0))})
        self.assertEqual(r['passed'],2);self.assertFalse(r['all_selected_passed'])
    def test_forged_pass(self):
        r=summarize(self.inv,['a'],{'a':dict(group='a',result=dict(state='passed',ran=2),process=dict(state='exited',returncode=0))})
        self.assertEqual(r['groups'][0]['state'],'invalid')
    def test_duplicate_selection(self):
        with self.assertRaises(ValueError):summarize(self.inv,['a','a'],{})

class V264(Base):
    def test_batch_continues(self):
        def fake(group,*a):
            if group=='recognition105':raise OSError()
            return dict(group=group,result=dict(state='passed',**self.report(6)),process=dict(state='exited',returncode=0))
        with patch.object(batch,'group_run',side_effect=fake):
            r=batch.batch(['recognition105','recognition106'],self.p/'out')
        self.assertEqual(r['passed'],6);self.assertFalse(r['all_selected_passed'])
        self.assertTrue((self.p/'out'/'coverage.json').is_file())
    def test_invalid_selection_no_write(self):
        with self.assertRaises(ValueError):batch.batch(['recognition105','recognition105'],self.p/'out')
        self.assertFalse((self.p/'out').exists())
