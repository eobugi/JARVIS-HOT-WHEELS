import unittest
from unittest.mock import patch
from pathlib import Path
import tempfile
import hashlib
import subprocess
from jarvis_hw import production_readiness_v349 as r

RT=dict(apple_silicon=False,python_supported=True,sqlite=True,tls_context=True,pillow_available=False,tesseract_on_path=False,swift_on_path=False)
GOOD=dict(complete=True,matched=1,expected=1,manifest_sha256='a'*64)

def passed(task,*_):return {'task':task,'state':'passed'}

class V345(unittest.TestCase):
    def test_bad_anchor(self):
        with self.assertRaises(ValueError):r.preflight('')
    def test_anchor_verified(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);(p/'x').write_bytes(b'x');m=hashlib.sha256(b'x').hexdigest()+'  x\n';(p/'MANIFEST.sha256').write_text(m)
            h=hashlib.sha256(m.encode()).hexdigest()
            with patch.object(r,'ROOT',p):
                self.assertTrue(r.preflight(h)[0]['complete'])
                (p/'x').write_bytes(b'y');self.assertFalse(r.preflight(h)[0]['complete'])
                with self.assertRaises(ValueError):r.preflight('0'*64)
    def test_no_runtime_on_bad_anchor(self):
        with patch.object(r,'inspect_runtime') as f:
            with self.assertRaises(ValueError):r.preflight(None)
            f.assert_not_called()

class V346(unittest.TestCase):
    def test_core_optional_separation(self):self.assertTrue(r.dependencies(RT)['core_ready']);self.assertFalse(r.dependencies(RT)['optional_ocr']['swift_on_path'])
    def test_missing_sqlite(self):self.assertFalse(r.dependencies(dict(RT,sqlite=False))['core_ready'])
    def test_no_apple_claim(self):self.assertFalse(r.dependencies(RT)['apple_silicon']);self.assertFalse(r.dependencies(RT)['apple_vision_tested'])

class V347(unittest.TestCase):
    def test_incomplete(self):
        with patch.object(r,'assess') as f:
            s=r.service_status({'complete':False});f.assert_not_called();self.assertEqual(s['pushover_next_step'],'verify_release')
    def test_observations_not_acceptance(self):
        s=r.service_status(GOOD);self.assertFalse(s['physical_alarm_verified']);self.assertFalse(s['ebay_entitlement_verified']);self.assertFalse(s['credentials_checked'])
    def test_no_sales_claim(self):self.assertFalse(r.service_status(GOOD)['sold_data_verified'])

class V348(unittest.TestCase):
    def test_business_real_process(self):self.assertEqual(r.business_task(45),passed('business'))
    def test_timeout(self):
        with patch.object(r.subprocess,'run',side_effect=subprocess.TimeoutExpired('x',1)):self.assertEqual(r.business_task(1)['state'],'timeout')
    def test_false_boolean(self):
        with patch.object(r.subprocess,'run',return_value=subprocess.CompletedProcess([],0,b'{"task":"business","passed":1,"simulation":true}',b'')):self.assertEqual(r.business_task(1)['state'],'failed')
    def test_env_clean(self):
        with patch.dict('os.environ',{'JARVIS_PUSHOVER_TOKEN':'secret'}),patch.object(r.subprocess,'run',return_value=subprocess.CompletedProcess([],1,b'',b'')) as f:
            r.business_task(1);self.assertNotIn('JARVIS_PUSHOVER_TOKEN',f.call_args.kwargs['env'])

class V349(unittest.TestCase):
    def test_no_production_even_if_passed(self):
        with patch.object(r,'preflight',return_value=(GOOD,RT)),patch.object(r,'run_task',side_effect=passed),patch.object(r,'business_task',return_value=passed('business')):
            x=r.run('a'*64);self.assertTrue(x['offline_passed']);self.assertFalse(x['production_ready']);self.assertFalse(x['m1_offline_reported']);self.assertFalse(x['notifications_sent'])
    def test_stop_after_failure(self):
        with patch.object(r,'preflight',return_value=(GOOD,RT)),patch.object(r,'run_task',return_value={'task':'alarms','state':'failed'}) as f,patch.object(r,'business_task') as b:
            self.assertFalse(r.run('a'*64)['offline_passed']);f.assert_called_once();b.assert_not_called()
    def test_no_tests_if_bad_integrity(self):
        with patch.object(r,'preflight',return_value=(dict(GOOD,complete=False),RT)),patch.object(r,'run_task') as f:
            self.assertEqual(r.run('a'*64)['tasks'],[]);f.assert_not_called()
    def test_optional_catalog(self):
        with patch.object(r,'preflight',return_value=(GOOD,dict(RT,apple_silicon=True))),patch.object(r,'run_task',side_effect=passed),patch.object(r,'business_task',return_value=passed('business')),patch.object(r,'catalog_task',return_value=passed('catalog')):
            x=r.run('a'*64,include_catalog=True);self.assertEqual(len(x['tasks']),4);self.assertTrue(x['m1_offline_reported']);self.assertFalse(x['production_ready'])
    def test_invalid_options(self):
        with self.assertRaises(ValueError):r.run('a'*64,timeout=True)
