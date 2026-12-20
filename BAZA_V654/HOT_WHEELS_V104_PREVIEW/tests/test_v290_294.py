import gc,io,sqlite3,tempfile,unittest,urllib.error
from pathlib import Path
from contextlib import closing,redirect_stdout
from unittest.mock import patch
from jarvis_hw import pushover_v127 as p,alarm_trial_store_v216 as s,alarm_trial_cli_v219 as cli,ebay_acceptance_v224 as ec,ebay_read_v221 as reader
H='0'*64; M='simulation'; T='2026-01-01T00:00:00Z'; ENV=dict(JARVIS_PUSHOVER_TOKEN='A'*30,JARVIS_PUSHOVER_USER='B'*30,JARVIS_PUSHOVER_DEVICE='iphone')
class V290(unittest.TestCase):
 def test_old_mutations_close(self):
  from tests import test_v120_124 as old
  import inspect
  src=inspect.getsource(old)
  self.assertNotIn('with sqlite3.connect(',src)
  self.assertEqual(src.count('with closing(sqlite3.connect(self.db)) as c, c:'),5)
class V291(unittest.TestCase):
 def test_http_error_closes(self):
  f=io.BytesIO(b'error');e=urllib.error.HTTPError('https://example.invalid',429,'x',{},f)
  with patch.object(p.urllib.request,'build_opener') as op:
   op.return_value.open.side_effect=e;self.assertEqual(p.http(object())[:2],(429,b'error'));self.assertTrue(f.closed)
 def send(self,code=200,raw=b'{"status":1,"receipt":"bad"}',valid_code=200):
  calls=[]
  def req(r):
   calls.append(r);return (valid_code,b'{"status":1,"devices":["iphone"]}',{}) if r.full_url==p.VALIDATE else (code,raw,{})
  return p.send('TEST','urgent',remaining=60,authorized=True,env=ENV,request=req,monotonic=lambda:0),calls
 def test_short_receipt(self):self.assertEqual(self.send()[0]['state'],'unknown')
 def test_valid_receipt(self):self.assertEqual(self.send(raw=b'{"status":1,"receipt":"'+b'R'*30+b'"}')[0]['state'],'accepted')
 def test_float_status(self):
  r,c=self.send(valid_code=200.0);self.assertEqual(r['state'],'failed');self.assertEqual(len(c),1)
  r,c=self.send(code=429.0);self.assertEqual(r['state'],'unknown');self.assertEqual(len(c),2)
 def test_float_poll(self):self.assertEqual(p.receipt_status('R'*30,authorized=True,env=ENV,request=lambda req:(200.0,b'{"status":1,"acknowledged":1,"expired":0}',{}))['state'],'unknown')
class V292(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.p=Path(self.tmp.name)/'db';s.create(self.p,H,M)
 def normal(self):
  s.claim(self.p,H,M,'normal');s.finish(self.p,H,M,'normal','accepted')
  with s.store(self.p,H,M) as (db,_):db.execute('UPDATE trials SET observed=1')
 def urgent(self):self.normal();s.claim(self.p,H,M,'urgent');s.finish(self.p,H,M,'urgent','accepted','R'*30)
 def mutate(self,sql):
  with closing(sqlite3.connect(self.p)) as db,db:db.execute(sql)
 def test_bad_observed(self):
  self.normal();self.mutate('UPDATE trials SET observed=2');self.assertRaises(ValueError,s.summary,self.p,H,M)
 def test_missing_polled(self):
  self.urgent();self.mutate("UPDATE trials SET poll_state='acknowledged' WHERE priority='urgent'");self.assertRaises(ValueError,s.summary,self.p,H,M)
 def test_missing_normal(self):
  self.urgent();self.mutate("DELETE FROM trials WHERE priority='normal'");self.assertRaises(ValueError,s.summary,self.p,H,M)
 def test_failed_has_observation(self):
  self.normal();self.mutate("UPDATE trials SET state='failed'");self.assertRaises(ValueError,s.summary,self.p,H,M)
 def test_write_rollback(self):
  self.normal()
  with self.assertRaises(ValueError):
   with s.store(self.p,H,M) as (db,_):db.execute('UPDATE trials SET observed=5')
  self.assertTrue(s.summary(self.p,H,M)['trials']['normal']['observed'])
 def test_bad_receipt(self):
  self.urgent();self.mutate("UPDATE trials SET receipt='bad' WHERE priority='urgent'");self.assertRaises(ValueError,s.summary,self.p,H,M)
class V293(unittest.TestCase):
 def test_missing_anchor(self):
  for module,action in [(cli,'normal'),(ec,'read')]:
   with patch.object(module,'preflight') as pre,redirect_stdout(io.StringIO()):self.assertEqual(module.main([action,'--confirm-live']),2);pre.assert_not_called()
 def test_existing_attempt_no_secret_prompt(self):
  with tempfile.TemporaryDirectory() as d:
   f=Path(d)/'alarm_trial_v219.sqlite';s.create(f,H,'local');s.claim(f,H,'local','normal')
   with patch.object(cli,'preflight',return_value={'local_ready':True,'manifest_sha256':H}),patch.object(cli,'credentials') as secret,patch.object(cli,'consent') as consent,redirect_stdout(io.StringIO()):
    self.assertEqual(cli.main(['normal','--state-dir',d,'--expected-manifest',H,'--confirm-live']),2);secret.assert_not_called();consent.assert_not_called()
 def test_urgent_before_normal_no_secret_prompt(self):
  with tempfile.TemporaryDirectory() as d:
   s.create(Path(d)/'alarm_trial_v219.sqlite',H,'local')
   with patch.object(cli,'preflight',return_value={'local_ready':True,'manifest_sha256':H}),patch.object(cli,'credentials') as secret,redirect_stdout(io.StringIO()):
    self.assertEqual(cli.main(['urgent','--state-dir',d,'--expected-manifest',H,'--confirm-live']),2);secret.assert_not_called()
 def test_read_already_reserved(self):
  with tempfile.TemporaryDirectory() as d,patch.object(ec,'preflight',return_value={'local_ready':True,'manifest_sha256':H}),patch.object(ec,'check_alarm_gate',return_value='12345678'),patch.object(ec.ledger,'check_session'),patch.object(ec.ledger,'status',return_value={'state':'reading'}),patch.object(ec.getpass,'getpass') as secret,redirect_stdout(io.StringIO()):
   self.assertEqual(ec.main(['read','--state-dir',d,'--expected-manifest',H,'--confirm-live']),2);secret.assert_not_called()
class V294(unittest.TestCase):
 def read(self,code=200,clock=lambda:T):return reader.read_once('Hot Wheels','fixture',authorized=True,request=lambda req:(code,b'{"total":0}',{}),clock=clock)
 def test_invalid_codes(self):
  for c in (200.0,429.0,True,None,99,600,[]):
   with self.subTest(c=c):self.assertEqual(self.read(c)['state'],'invalid_response')
 def test_clock_exception(self):
  def bad():raise OSError('clock')
  self.assertEqual(self.read(clock=bad)['state'],'invalid_response')
 def test_real_network_exception(self):
  def bad(req):raise OSError('network')
  self.assertEqual(reader.read_once('Hot Wheels','fixture',authorized=True,request=bad,clock=lambda:T)['state'],'network_unknown')
 def test_valid_empty_and_rate_limit(self):self.assertEqual(self.read()['state'],'empty');self.assertEqual(self.read(429)['state'],'rate_limited')
if __name__=='__main__':unittest.main()
