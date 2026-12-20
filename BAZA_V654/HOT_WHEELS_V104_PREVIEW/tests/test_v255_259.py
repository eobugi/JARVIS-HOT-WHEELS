import json,os,sys,tempfile,unittest
from pathlib import Path
from terminal_probe_v255 import converse
from crash_probe_v256 import run as crash
from regression_process_v257 import run
from regression_result_v258 import classify
from regression_suite_v259 import GROUPS,group_run

class Base(unittest.TestCase):
    def setUp(self):self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.p=Path(self.tmp.name)
class V255(Base):
    def probe(self,code,timeout=5):return converse([sys.executable,'-B','-c',code],{'PATH':os.defpath},b'READ',b'STOP\n',timeout)
    def test_roundtrip(self):
        status,sent,seen=self.probe("print('READ',flush=True);print(input())");self.assertEqual(status,0);self.assertTrue(sent);self.assertIn(b'STOP',seen)
    def test_eof_without_prompt(self):
        status,sent,_=self.probe('pass');self.assertEqual(status,0);self.assertFalse(sent)
    def test_tty_closed_before_exit(self):
        status,sent,_=self.probe("import os,time;os.close(0);os.close(1);os.close(2);time.sleep(.25)");self.assertEqual(status,0);self.assertFalse(sent)
    def test_timeout(self):
        with self.assertRaises(TimeoutError):self.probe('import time;time.sleep(20)',1)
class V256(Base):
    def test_imports(self):
        p=crash('from test_v135_139 import evidence;from jarvis_hw import one_shot_v137;assert evidence()',self.p/'x');self.assertEqual(p.returncode,0,p.stderr)
    def test_exit(self):self.assertEqual(crash('import os;os._exit(73)',self.p/'x').returncode,73)
    def test_env(self):
        from unittest.mock import patch
        with patch.dict(os.environ,{'JARVIS_PUSHOVER_TOKEN':'fake-secret'}):p=crash("import os;assert 'JARVIS_PUSHOVER_TOKEN' not in os.environ",self.p/'x')
        self.assertEqual(p.returncode,0,p.stderr)
    def test_network_block(self):
        p=crash("import socket;socket.getaddrinfo('localhost',80)",self.p/'x');self.assertNotEqual(p.returncode,0);self.assertIn(b'offline crash probe',p.stderr)
class V257(Base):
    def execute(self,code,timeout=5):return run([sys.executable,'-B','-c',code],cwd=self.p,env={'PATH':os.defpath},log=self.p/'log',timeout=timeout)
    def test_success(self):self.assertEqual(self.execute("print('done')")['returncode'],0);self.assertIn(b'done',(self.p/'log').read_bytes())
    def test_failure(self):self.assertEqual(self.execute('raise SystemExit(4)')['returncode'],4)
    def test_timeout_log(self):self.assertEqual(self.execute("import time;print('partial',flush=True);time.sleep(30)",1)['state'],'timeout');self.assertIn(b'partial',(self.p/'log').read_bytes())
class V258(Base):
    def check(self,process=None,**change):
        data=dict(ran=3,expected=3,failures=0,errors=0,skipped=0,expected_failures=0,unexpected_successes=0);data.update(change);path=self.p/'result';path.write_text(json.dumps(data));return classify(process or {'state':'exited','returncode':0},path,3)['state']
    def test_pass(self):self.assertEqual(self.check(),'passed')
    def test_partial(self):self.assertEqual(self.check(ran=2),'incomplete')
    def test_failure(self):self.assertEqual(self.check(failures=1),'failed');self.assertEqual(self.check(skipped=1),'failed')
    def test_timeout_even_if_result_exists(self):self.assertEqual(self.check({'state':'timeout','returncode':-9}),'timeout')
class V259(Base):
    def test_allowlist(self):
        self.assertIn('recovery',GROUPS)
        with self.assertRaises(ValueError):group_run('live',self.p/'out')
    def test_isolated_temp_and_result(self):
        from unittest.mock import patch
        import regression_suite_v259 as suite
        def fake(argv,**kw):
            env=kw['env'];self.assertFalse(Path(env['TMPDIR']).resolve().is_relative_to(suite.ROOT));self.assertNotIn('JARVIS_PUSHOVER_TOKEN',env)
            n=GROUPS['pty'][1];Path(argv[-1]).write_text(json.dumps(dict(ran=n,expected=n,failures=0,errors=0,skipped=0,expected_failures=0,unexpected_successes=0)))
            return dict(state='exited',returncode=0,seconds=0)
        with patch.object(suite,'run',side_effect=fake):r=group_run('pty',self.p/'out')
        self.assertEqual(r['result']['state'],'passed')
        with self.assertRaises(FileExistsError):group_run('pty',self.p/'out')
