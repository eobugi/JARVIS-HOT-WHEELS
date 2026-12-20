import json, tempfile, unittest, threading, re, subprocess, sys, os
from pathlib import Path
from urllib.request import build_opener, ProxyHandler, Request
from urllib.parse import urlencode
from urllib.error import HTTPError
from app import runtime, trial, gui_backup
from app.ui import Data, UI, LocalServer, NAV
from app.local_restore import restore
from app.audit import inspect

class Release35(unittest.TestCase):
 def setUp(self):
  self.t=tempfile.TemporaryDirectory();self.root=Path(self.t.name)/'trial';self.root.mkdir();trial.seed(self.root);self.d=Data(self.root/'catalog.sqlite3',self.root/'photos',True)
 def tearDown(self):self.d.close();self.t.cleanup()
 def test_trial_counts_and_profit(self):
  self.assertEqual(len(self.d.catalog.all()),4);self.assertEqual(self.d.monitor.report('2026-12-07')['recorded_profit_before_tax_eur'],'3.50');self.assertEqual(len(self.d.stock.drafts()),1);self.assertTrue(inspect(self.d.catalog.db,self.d.photos)['ok'])
 def test_trial_banners_all_routes(self):
  for p in NAV:self.assertIn(b'TRYB PR',UI(self.d,'token').page(p))
  self.d.trial=False;self.assertNotIn(b'TRYB PR',UI(self.d,'token').page('/'))
 def test_trial_refuses_existing(self):
  with self.assertRaises(ValueError):trial.seed(self.root)
  self.assertEqual(len(self.d.catalog.all()),4)
 def test_trial_refuses_explicit_data_dir(self):
  p=Path(self.t.name)/'untouched';r=subprocess.run([sys.executable,'-m','app.ui','--trial','--data-dir',str(p)],capture_output=True,timeout=10);self.assertNotEqual(r.returncode,0);self.assertFalse(p.exists())
 def test_preflight(self):
  p=Path(self.t.name)/'new';self.assertEqual(runtime.preflight(p),p.resolve());self.assertEqual(list(p.iterdir()),[])
 def test_lock(self):
  with runtime.exclusive(self.root):
   with self.assertRaises(RuntimeError):
    with runtime.exclusive(self.root):pass
  with runtime.exclusive(self.root):pass
 def test_lock_cross_process(self):
  with runtime.exclusive(self.root):
   r=subprocess.run([sys.executable,'-c','from app.runtime import exclusive; import sys;\nwith exclusive(sys.argv[1]): pass',str(self.root)],capture_output=True,timeout=10);self.assertNotEqual(r.returncode,0);self.assertIn(b'JARVIS',r.stderr)
 def test_symlink_lock(self):
  (self.root/'.jarvis.lock').symlink_to(self.root/'catalog.sqlite3')
  with self.assertRaises(OSError):
   with runtime.exclusive(self.root):pass
 def test_location_filter(self):
  self.assertEqual([r['sku'] for r in self.d.locations.rows(location='test-a1')],['TEST-01','TEST-02']);self.assertEqual(self.d.locations.rows('test-04')[0]['location'],'');self.d.locations.assign(['TEST-04'],'B2/BOX03',True);self.assertEqual(self.d.locations.rows(location='B2/BOX03')[0]['sku'],'TEST-04')
 def test_location_atomic(self):
  with self.assertRaises(ValueError):self.d.locations.assign(['TEST-01','TEST-03'],'B2',True)
  self.assertEqual(self.d.locations.rows('TEST-01')[0]['location'],'TEST-A1')
 def test_location_invalid(self):
  for bad in ['<script>','x\n','', ' A1','a'*41]:
   with self.assertRaises(ValueError):self.d.locations.assign(['TEST-01'],bad,True)
  with self.assertRaises(ValueError):self.d.locations.assign(['TEST-01'],'B2',False)
 def test_backup_explicit_unique_and_restore(self):
  with self.assertRaises(ValueError):gui_backup.create(self.root,False)
  a=gui_backup.create(self.root,True);b=gui_backup.create(self.root,True);self.assertNotEqual(a['file'],b['file']);self.assertTrue(a['archive_verified']);dest=Path(self.t.name)/'restored';restore(a['file'],dest,a['sha256'],'RESTORE_TO_NEW_DIRECTORY');d=Data(dest/'catalog.sqlite3',dest/'photos');self.addCleanup(d.close);self.assertEqual(d.locations.rows('TEST-01')[0]['location'],'TEST-A1');self.assertEqual(len(d.stock.drafts()),1)
 def test_backup_missing_photo(self):
  Path(self.d.catalog.get('TEST-01').photos[0]).unlink();a=gui_backup.create(self.root,True);self.assertFalse(a['archive_verified'])
 def test_backup_symlink(self):
  other=Path(self.t.name)/'other';other.mkdir();(self.root/'backups').symlink_to(other,target_is_directory=True)
  with self.assertRaises(ValueError):gui_backup.create(self.root,True)
  self.assertEqual(list(other.iterdir()),[])
 def test_http_new_workflow(self):
  self.d.close();self.d=Data(self.root/'catalog.sqlite3',self.root/'photos',True)
  with LocalServer(self.root/'catalog.sqlite3',self.root/'photos',trial=True) as server:
   t=threading.Thread(target=server.serve_forever);t.start();o=build_opener(ProxyHandler({}))
   try:
    def get(path):
     with o.open(server.url+path,timeout=5) as r:return r.read().decode()
    page=get('/locations');self.assertIn('TRYB PRÓBNY',page);token=re.search(r'name="csrf" value="([^"]+)"',page).group(1)
    def post(path,fields):
     data=urlencode({'csrf':token,**fields},doseq=True).encode()
     with o.open(Request(server.url+path,data=data,headers={'Origin':server.url,'Content-Type':'application/x-www-form-urlencoded'}),timeout=5) as r:return r.read().decode()
    self.assertIn('Zapisano fizyczne miejsce',post('/assign-location',{'skus':['TEST-01'],'location':'BOX7','confirmed':'yes'}));self.assertIn('BOX7',get('/locations?location=BOX7'))
    with self.assertRaises(HTTPError):post('/local-backup',{})
    self.assertIn('archive_verified',post('/local-backup',{'confirmed':'yes'}));self.assertEqual(len(list((self.root/'backups').glob('*.zip'))),1)
   finally:server.shutdown();t.join()

class Manifest35(unittest.TestCase):
 def test_release_manifest_detects_tamper(self):
  from verify_release import verify
  from hashlib import sha256
  with tempfile.TemporaryDirectory() as t:
   root=Path(t);(root/'app').mkdir();names=['verify_release.py','START_PROBA.command','START_JARVIS.command','app/ui.py','app/__init__.py']
   for name in names:(root/name).write_text('test')
   (root/'RELEASE.sha256').write_text(''.join(f'{sha256((root/n).read_bytes()).hexdigest()}  {n}\n' for n in names));self.assertEqual(verify(root),5)
   (root/'app/evil.py').write_text('test');self.assertRaises(ValueError,verify,root);(root/'app/evil.py').unlink();(root/'app/ui.py').write_text('changed');self.assertRaises(ValueError,verify,root)
