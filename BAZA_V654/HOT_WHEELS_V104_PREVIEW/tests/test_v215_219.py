import unittest,tempfile,hashlib,io,json,os
from pathlib import Path
from contextlib import redirect_stdout
from unittest.mock import patch
from jarvis_hw import runtime_preflight_v215 as p,alarm_trial_store_v216 as s,alarm_trial_send_v217 as send,alarm_trial_observe_v218 as o,alarm_trial_cli_v219 as cli
H='0'*64;M='simulation';T='2026-01-01T00:00:00Z';R='R'*30
ENV=dict(JARVIS_PUSHOVER_TOKEN='A'*30,JARVIS_PUSHOVER_USER='B'*30,JARVIS_PUSHOVER_DEVICE='iphone')
def fake(*a,**k):return dict(state='accepted',provider_id=R)
def ack(receipt,**k):return dict(state='acknowledged',receipt=receipt)
class Runtime215(unittest.TestCase):
 def setUp(self):
  self.t=tempfile.TemporaryDirectory();self.addCleanup(self.t.cleanup);self.d=Path(self.t.name);self.root=self.d/'release';self.root.mkdir();(self.root/'data').write_bytes(b'abc');(self.root/'MANIFEST.sha256').write_text(hashlib.sha256(b'abc').hexdigest()+'  data\n');self.state=self.d/'state';self.state.mkdir(mode=0o700)
 def test_valid(self):
  r=p.preflight(self.root,self.state);self.assertTrue(r['release_complete']);self.assertTrue(r['private_external_state']);self.assertTrue(r['sqlite']);self.assertFalse(r['network_used'])
 def test_inside(self):
  d=self.root/'state';d.mkdir(mode=0o700);self.assertFalse(p.preflight(self.root,d)['private_external_state'])
 def test_ancestor(self):
  with self.assertRaises(ValueError):p.state_directory(self.root,self.d)
 def test_permissions(self):
  self.state.chmod(0o755);self.assertFalse(p.preflight(self.root,self.state)['private_external_state'])
 def test_corrupt(self):
  (self.root/'data').write_bytes(b'changed');self.assertFalse(p.preflight(self.root,self.state)['local_ready'])
 def test_platform(self):
  with patch.object(p.platform,'system',return_value='Linux'):self.assertFalse(p.preflight(self.root,self.state)['apple_silicon_runtime'])
class Base(unittest.TestCase):
 def setUp(self):
  self.t=tempfile.TemporaryDirectory();self.addCleanup(self.t.cleanup);self.path=Path(self.t.name)/'trial';s.create(self.path,H,M)
 def send(self,priority='normal',transport=fake):return send.run(self.path,H,M,priority,authorized=True,transport=transport,env=ENV)
 def observe(self,priority='normal'):return o.observe(self.path,H,M,priority,seen=True,heard=True,locked=True,ack=priority=='urgent',confirmed=True)
 def urgent(self):self.send();self.observe();self.send('urgent')
 def poll(self,lookup=ack,now=T):return o.poll(self.path,H,M,now,authorized=True,lookup=lookup,env=ENV)
class Store216(Base):
 def test_empty(self):self.assertFalse(s.summary(self.path,H,M)['trial_sequence_complete']);self.assertEqual(self.path.stat().st_mode&0o777,0o600)
 def test_no_overwrite(self):
  with self.assertRaises(FileExistsError):s.create(self.path,H,M)
 def test_hash(self):
  with self.assertRaises(ValueError):s.summary(self.path,'1'*64,M)
 def test_mode(self):
  with self.assertRaises(ValueError):s.summary(self.path,H,'local')
 def test_urgent_before_normal(self):
  with self.assertRaises(ValueError):s.claim(self.path,H,M,'urgent')
 def test_crash(self):
  s.claim(self.path,H,M,'normal');self.assertEqual(s.summary(self.path,H,M)['trials']['normal']['state'],'sending')
  with self.assertRaises(ValueError):s.claim(self.path,H,M,'normal')
 def test_private(self):
  self.path.chmod(0o644)
  with self.assertRaises(ValueError):s.summary(self.path,H,M)
class Send217(Base):
 def test_explicit(self):
  with self.assertRaises(ValueError):send.run(self.path,H,M,'normal',transport=fake,env=ENV)
 def test_default_no_sim_network(self):
  with self.assertRaises(ValueError):send.run(self.path,H,M,'normal',authorized=True,env=ENV)
 def test_wrong_device(self):
  with self.assertRaises(ValueError):send.run(self.path,H,M,'normal',authorized=True,transport=fake,env=dict(ENV,JARVIS_PUSHOVER_DEVICE='ipad'))
 def test_malformed_secret_no_claim(self):
  with self.assertRaises(ValueError):send.run(self.path,H,M,'normal',authorized=True,transport=fake,env=dict(ENV,JARVIS_PUSHOVER_USER='bad'))
  self.assertEqual(s.summary(self.path,H,M)['trials'],{})
 def test_claim_before_send(self):
  def transport(msg,priority,**kw):
   self.assertIn('TEST JARVIS',msg);self.assertEqual(s.summary(self.path,H,M)['trials']['normal']['state'],'sending');return fake()
  self.assertEqual(self.send(transport=transport)['state'],'accepted')
 def test_no_retry(self):
  def fail(*a,**k):raise TimeoutError()
  self.assertEqual(self.send(transport=fail)['state'],'unknown')
  with self.assertRaises(ValueError):self.send()
 def test_bad_receipt(self):
  self.send();self.observe();self.assertEqual(self.send('urgent',lambda *a,**k:dict(state='accepted',provider_id='bad'))['state'],'unknown')
 def test_no_secret_output(self):
  self.urgent();r=json.dumps(s.summary(self.path,H,M));self.assertNotIn(R,r);self.assertNotIn(ENV['JARVIS_PUSHOVER_TOKEN'],r)
 def test_actual_adapter_mock_http(self):
  from jarvis_hw import pushover_v127 as adapter
  from urllib.parse import parse_qs
  calls=[]
  def request(req):
   body=parse_qs(req.data.decode());calls.append((req.full_url,body))
   if req.full_url==adapter.VALIDATE:return 200,b'{"status":1,"devices":["iphone"]}',{}
   return 200,json.dumps(dict(status=1,request='N'*30,receipt=R)).encode(),{}
  def transport(*a,**k):return adapter.send(*a,**k,request=request)
  self.send(transport=transport);self.observe();self.send('urgent',transport)
  self.assertEqual(len(calls),4);self.assertEqual(calls[1][1]['priority'],['0']);self.assertEqual(calls[3][1]['priority'],['2']);self.assertEqual(calls[3][1]['sound'],['siren']);self.assertEqual(calls[3][1]['device'],['iphone'])
class Observe218(Base):
 def test_not_heard(self):
  self.send()
  with self.assertRaises(ValueError):o.observe(self.path,H,M,'normal',seen=True,heard=False,locked=True,confirmed=True)
  with self.assertRaises(ValueError):self.send('urgent')
 def test_no_accept(self):
  with self.assertRaises(ValueError):self.observe()
 def test_urgent_needs_ack(self):
  self.urgent()
  with self.assertRaises(ValueError):o.observe(self.path,H,M,'urgent',seen=True,heard=True,locked=True,confirmed=True)
 def test_mismatch_and_throttle(self):
  self.urgent();self.assertEqual(self.poll(lambda *a,**k:dict(state='acknowledged',receipt='X'*30))['state'],'unknown');self.assertEqual(self.poll()['state'],'throttled')
 def test_terminal(self):
  self.urgent();self.assertEqual(self.poll()['state'],'acknowledged');self.assertFalse(self.poll()['lookup_performed'])
 def test_rollback(self):
  self.urgent();self.poll(lambda receipt,**k:dict(state='pending',receipt=receipt))
  with self.assertRaises(ValueError):self.poll(now='2025-12-31T23:59:59Z')
 def test_complete_but_not_physical(self):
  self.urgent();self.observe('urgent');self.poll();r=s.summary(self.path,H,M);self.assertTrue(r['trial_sequence_complete']);self.assertFalse(r['physical_verified']);self.assertFalse(r['ebay_authorized'])
 def test_pending_no_complete(self):
  self.urgent();self.observe('urgent');self.poll(lambda receipt,**k:dict(state='pending',receipt=receipt));self.assertFalse(s.summary(self.path,H,M)['trial_sequence_complete'])
class CLI219(unittest.TestCase):
 def test_rehearsal(self):
  r=cli.rehearsal();self.assertTrue(r['trial']['trial_sequence_complete']);self.assertFalse(r['notification_sent']);self.assertFalse(r['legacy']['notifications_sent'])
 def test_resume(self):
  with redirect_stdout(io.StringIO()) as out:self.assertEqual(cli.main(['resume']),0)
  self.assertEqual(json.loads(out.getvalue())['diagnostic']['next_action']['id'],'forwarding_disabled')
 def test_live_linux_blocks_before_credentials(self):
  with tempfile.TemporaryDirectory() as d,patch.object(cli,'preflight',return_value=dict(local_ready=False,manifest_sha256=H)),patch.object(cli,'credentials') as c,redirect_stdout(io.StringIO()) as out:
   self.assertEqual(cli.main(['normal','--state-dir',d,'--confirm-live']),2);c.assert_not_called();self.assertNotIn(R,out.getvalue())
if __name__=='__main__':unittest.main()
