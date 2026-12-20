import unittest
from unittest.mock import patch
import subprocess
import json
from jarvis_hw import smoke_environment_v225 as env, smoke_worker_v226 as worker, smoke_runner_v227 as runner, smoke_plan_v228 as plan, smoke_cli_v229 as cli

class V225(unittest.TestCase):
    def test_runtime(self):
        r=env.inspect_runtime(); self.assertTrue(r['sqlite']);self.assertTrue(r['python_supported']);self.assertIn('swift_on_path',r)
    def test_sql_failure(self):
        import sqlite3
        with patch.object(env.sqlite3,'connect',side_effect=sqlite3.Error):self.assertFalse(env.inspect_runtime()['sqlite'])
    def test_tls_failure(self):
        with patch.object(env.ssl,'create_default_context',side_effect=OSError):self.assertFalse(env.inspect_runtime()['tls_context'])

class V226(unittest.TestCase):
    def test_block_socket(self):
        with self.assertRaises(PermissionError):worker.guard('socket.connect',())
    def test_block_spawn(self):
        with self.assertRaises(PermissionError):worker.guard('subprocess.Popen',())
    def test_block_ctypes(self):
        with self.assertRaises(PermissionError):worker.guard('ctypes.dlopen',())
    def test_allow_file(self):worker.guard('open',())
    def test_alarm_real_simulation(self):
        from jarvis_hw.alarm_trial_cli_v219 import rehearsal
        r=rehearsal();self.assertTrue(worker.alarm_ok(r));r['notification_sent']=True;self.assertFalse(worker.alarm_ok(r))
    def test_ebay_real_simulation(self):
        from jarvis_hw.ebay_acceptance_v224 import demo
        r=demo();self.assertTrue(worker.ebay_ok(r));r['read']['prices_are_sold']=True;self.assertFalse(worker.ebay_ok(r))
    def test_bad_task(self):self.assertEqual(worker.main(['live']),2)

class V227(unittest.TestCase):
    def test_environment(self):
        with patch.dict('os.environ',{'JARVIS_PUSHOVER_TOKEN':'secret','PYTHONPATH':'unsafe','HTTPS_PROXY':'unsafe'}):self.assertEqual(set(runner.child_env('/tmp')),{'PATH','HOME','TMPDIR','LANG','LC_ALL'})
    def test_actual_alarms(self):self.assertEqual(runner.run_task('alarms')['state'],'passed')
    def test_actual_ebay(self):self.assertEqual(runner.run_task('ebay')['state'],'passed')
    def test_timeout(self):
        with patch.object(runner.subprocess,'run',side_effect=subprocess.TimeoutExpired('test',1)):self.assertEqual(runner.run_task('ebay',1)['state'],'timeout')
    def test_bad_input(self):
        for task,t in [('live',1),('alarms',0),('alarms',True)]:
            with self.assertRaises(ValueError):runner.run_task(task,t)
    def test_output_filtered(self):
        with patch.object(runner.subprocess,'run',return_value=subprocess.CompletedProcess([],0,b'{"task":"alarms","passed":true,"simulation":true,"secret":"x"}',b'')):self.assertEqual(runner.run_task('alarms'),{'task':'alarms','state':'failed'})
    def test_exit_failure(self):
        with patch.object(runner.subprocess,'run',return_value=subprocess.CompletedProcess([],1,b'{"task":"alarms","passed":true,"simulation":true}',b'')):self.assertEqual(runner.run_task('alarms')['state'],'failed')

class V228(unittest.TestCase):
    def setup_mocks(self,complete=True,sqlite=True):
        return patch.multiple(plan,verify=unittest.mock.Mock(return_value=dict(complete=complete,matched=1,expected=1,manifest_sha256='a'*64)),inspect_runtime=unittest.mock.Mock(return_value=dict(python_supported=True,sqlite=sqlite,tls_context=True)))
    def test_anchor(self):
        with self.assertRaises(ValueError):plan.run_smoke('wrong')
    def test_incomplete(self):
        with self.setup_mocks(False),patch.object(plan,'run_task') as f:
            r=plan.run_smoke('a'*64);f.assert_not_called();self.assertFalse(r['smoke_passed'])
    def test_missing_sqlite(self):
        with self.setup_mocks(sqlite=False),patch.object(plan,'run_task') as f:
            r=plan.run_smoke('a'*64);f.assert_not_called();self.assertFalse(r['smoke_passed'])
    def test_stop_first_failure(self):
        with self.setup_mocks(),patch.object(plan,'run_task',return_value={'task':'alarms','state':'timeout'}) as f:
            r=plan.run_smoke('a'*64);self.assertEqual(f.call_count,1);self.assertFalse(r['smoke_passed'])
    def test_success_no_live(self):
        with self.setup_mocks(),patch.object(plan,'run_task',side_effect=lambda t,timeout:{'task':t,'state':'passed'}):
            r=plan.run_smoke('a'*64);self.assertTrue(r['smoke_passed']);self.assertFalse(r['physical_alarm_verified']);self.assertFalse(r['live_ebay_verified']);self.assertEqual(r['next_pushover_step'],'normal_sound_retest')

class V229(unittest.TestCase):
    def test_success(self):
        with patch.object(cli,'run_smoke',return_value={'smoke_passed':True}),patch('builtins.print') as p:
            self.assertEqual(cli.main(['--expected-manifest','a'*64]),0);self.assertTrue(json.loads(p.call_args.args[0])['smoke_passed'])
    def test_failure(self):
        with patch.object(cli,'run_smoke',return_value={'smoke_passed':False}),patch('builtins.print'):self.assertEqual(cli.main(['--expected-manifest','a'*64]),1)
    def test_error_no_secret(self):
        with patch.object(cli,'run_smoke',side_effect=ValueError('secret')),patch('builtins.print') as p:
            self.assertEqual(cli.main(['--expected-manifest','a'*64]),2);self.assertNotIn('secret',p.call_args.args[0])
