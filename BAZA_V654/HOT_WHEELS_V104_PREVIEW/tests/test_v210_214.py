import unittest,tempfile,hashlib,json,io
from pathlib import Path
from contextlib import redirect_stdout
from jarvis_hw import push_setup_v210 as s,push_diagnostics_v211 as d,release_verify_v212 as v,chat_export_v213 as c,handoff_v214 as h
OBS=dict(account='yes',email_verified='yes',iphone_registered='yes',received_reported='yes',normal_sound='no')
RAW=b'# Test\n\n## You\n\nstart\n\n## ChatGPT\n\nend\n'
ANCHORS=dict(title='Test',first='start',last='end')
class Setup210(unittest.TestCase):
 def test_no_sound(self):self.assertEqual(s.assess(OBS)['next_step'],'normal_sound_retest')
 def test_missing(self):self.assertEqual(s.assess({})['next_step'],'account')
 def test_email(self):self.assertEqual(s.assess({'account':'yes'})['next_step'],'email_verified')
 def test_secret_rejected(self):
  with self.assertRaises(ValueError):s.assess({'token':'secret'})
 def test_sound_without_receipt(self):
  with self.assertRaises(ValueError):s.assess({'normal_sound':'yes'})
 def test_declared_all_not_accepted(self):
  r=s.assess(dict(OBS,normal_sound='yes',urgent_sound='yes',urgent_ack='yes'));self.assertEqual(r['next_step'],'local_m1_acceptance');self.assertFalse(r['physical_acceptance']);self.assertFalse(r['ebay_ready'])
class Diagnostics211(unittest.TestCase):
 def test_forwarding(self):self.assertEqual(d.plan(OBS)['next_action']['id'],'forwarding_disabled')
 def test_silent(self):self.assertEqual(d.plan(dict(OBS,forwarding_disabled='yes'))['next_action']['id'],'silent_disabled')
 def test_focus(self):self.assertEqual(d.plan(dict(OBS,forwarding_disabled='yes',silent_disabled='yes'))['next_action']['id'],'focus_disabled')
 def test_test(self):
  r=d.plan(dict(OBS,forwarding_disabled='yes',silent_disabled='yes',focus_disabled='yes'));self.assertEqual(r['next_action']['id'],'normal_web_test');self.assertIn('Priority Normal',r['next_action']['instruction']);self.assertFalse(r['notification_sent'])
 def test_urgent(self):self.assertEqual(d.plan(dict(OBS,normal_sound='yes'))['next_action']['id'],'urgent_consent')
class Verify212(unittest.TestCase):
 def setUp(self):
  self.t=tempfile.TemporaryDirectory();self.addCleanup(self.t.cleanup);self.p=Path(self.t.name);(self.p/'file').write_bytes(b'test');(self.p/'MANIFEST.sha256').write_text(hashlib.sha256(b'test').hexdigest()+'  file\n')
 def test_valid(self):self.assertTrue(v.verify(self.p)['complete'])
 def test_modified(self):
  (self.p/'file').write_bytes(b'changed');self.assertEqual(v.verify(self.p)['mismatched'],['file'])
 def test_missing(self):
  (self.p/'file').unlink();self.assertEqual(v.verify(self.p)['missing'],['file'])
 def test_extra(self):
  (self.p/'extra').touch();self.assertEqual(v.verify(self.p)['extra'],['extra'])
 def test_symlink(self):
  (self.p/'link').symlink_to(self.p/'file');self.assertEqual(v.verify(self.p)['unsafe'],['link'])
 def test_anchor(self):
  with self.assertRaises(ValueError):v.verify(self.p,'0'*64)
 def test_traversal(self):
  (self.p/'MANIFEST.sha256').write_text('0'*64+'  ../x\n')
  with self.assertRaises(ValueError):v.verify(self.p)
 def test_duplicate(self):
  m=self.p/'MANIFEST.sha256';m.write_text(m.read_text()*2)
  with self.assertRaises(ValueError):v.verify(self.p)
class Chat213(unittest.TestCase):
 def test_valid(self):
  r=c.audit(RAW,**ANCHORS);self.assertTrue(r['structural_match']);self.assertFalse(r['server_completeness_verified']);self.assertEqual(r['sha256'],hashlib.sha256(RAW).hexdigest())
 def test_stale(self):self.assertFalse(c.audit(RAW,**dict(ANCHORS,last='new end'))['structural_match'])
 def test_title(self):self.assertFalse(c.audit(RAW,**dict(ANCHORS,title='Other'))['structural_match'])
 def test_one_role(self):self.assertFalse(c.audit(b'# Test\n## You\nstart\nend',**ANCHORS)['structural_match'])
 def test_code_heading(self):
  r=c.audit(RAW.replace(b'end',b'```\n## You\n```\nend'),**ANCHORS);self.assertTrue(r['structural_match']);self.assertEqual(r['user_messages'],1)
 def test_truncation(self):self.assertFalse(c.audit(RAW[:-2],**ANCHORS)['structural_match'])
 def test_no_anchors(self):
  with self.assertRaises(ValueError):c.audit(RAW,title='Test',first='',last='end')
 def test_wrong_format(self):
  with tempfile.TemporaryDirectory() as t:
   p=Path(t)/'chat.html';p.write_bytes(RAW)
   with self.assertRaises(ValueError):c.audit_file(p,**ANCHORS)
class Handoff214(unittest.TestCase):
 def test_resume(self):
  with tempfile.TemporaryDirectory() as t:
   p=Path(t);(p/'PUSHOVER_RESUME_V214.json').write_text(json.dumps(OBS));r=h.resume(p);self.assertEqual(r['priority'][0],'normal_sound_retest');self.assertEqual(r['history'],'PARTIAL');self.assertFalse(r['network_used'])
 def test_cli_no_secret(self):
  with tempfile.TemporaryDirectory() as t,redirect_stdout(io.StringIO()) as out:
   p=Path(t);(p/'PUSHOVER_RESUME_V214.json').write_text(json.dumps(dict(OBS,token='SECRET')));self.assertEqual(h.main(['resume','--root',t]),2);self.assertNotIn('SECRET',out.getvalue())
 def test_cli_stale(self):
  with tempfile.TemporaryDirectory() as t,redirect_stdout(io.StringIO()):
   p=Path(t)/'chat.txt';p.write_bytes(RAW);self.assertEqual(h.main(['chat','--export',str(p),'--title','Test','--first','start','--last','new']),1)
