import unittest,tempfile,zipfile,json,io,csv
from pathlib import Path
from hashlib import sha256
from unittest.mock import patch
from app import device_check,photo_acceptance,capture_approval,archive_rotation,evidence_conflicts
from app.ui import Data,UI
from app.catalog import Car
from app.comps import Comp
from app.browser_capture import HEADER
D='2026-12-07'; URL='https://www.ebay.de/itm/266591231438'
def rows(title='Hot Wheels Acura Integra GSR KW FYD03 weiß',kind='fixed',ship='2',url=URL):
 b=io.StringIO();w=csv.writer(b,delimiter='\t');w.writerow(HEADER);w.writerow([url,title,kind,'5',ship,D]);return b.getvalue()
class Test75(unittest.TestCase):
 def setUp(self):
  t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.p=Path(t.name);self.d=Data(self.p/'db',self.p/'photos');self.addCleanup(self.d.close)
  self.car=Car('A','Acura','Acura Integra GSR','Hot Wheels','HW Speed Graphics','2019','FYD03','9/10 KW','white','sealed','new',(),'test','confirmed');self.d.catalog.add_many([self.car])
 def test_no_swift_linux(self):
  with patch('app.device_check.sys.platform','linux'),patch('app.device_check.subprocess.run') as r:self.assertIsNone(device_check.swift_path());r.assert_not_called()
 def test_capability_report(self):
  r=device_check.report();self.assertFalse(r['installed_anything']);self.assertFalse(r['vision_executed']);self.assertFalse(r['network_used'])
 def test_reference_photos(self):self.assertEqual(len(photo_acceptance.inputs()[1]),10)
 def test_score(self):
  exp,_=photo_acceptance.inputs();result=[{'observation':r,'reason':'fixture'} for r in exp];self.assertEqual(sum(r['candidate_matches_reference'] for r in photo_acceptance.evaluate(exp,result)),10)
 def test_score_missing(self):self.assertRaises(ValueError,photo_acceptance.evaluate,photo_acceptance.inputs()[0],[])
 def test_score_bad_hash(self):
  exp,_=photo_acceptance.inputs();res=[{'observation':dict(r),'reason':'fixture'} for r in exp];res[0]['observation']['sha256']='bad';self.assertRaises(ValueError,photo_acceptance.evaluate,exp,res)
 def test_ocr_blocked(self):
  with patch('app.photo_acceptance.vision_local.native',side_effect=ValueError('not available')),patch('app.photo_acceptance.photo_compare.rank',side_effect=ValueError('not available')):r=photo_acceptance.run();self.assertEqual(r['native_ocr'],'not_run');self.assertIsNone(r['reference_match_count'])
 def approve(self,tsv=None,selected=None,confirm=True):return capture_approval.store(self.d.comps,'A',rows() if tsv is None else tsv,D,['266591231438'] if selected is None else selected,'synthetic test, inspected in fixture',confirm)
 def test_active_only(self):self.assertEqual(self.approve(),1);self.assertEqual(self.d.comps.all()[0].kind,'active');self.assertEqual(self.d.comps.summarize('A',D)['sold']['count'],0)
 def test_no_confirm(self):self.assertRaises(ValueError,self.approve,confirm=False);self.assertFalse(self.d.comps.all())
 def test_auction(self):self.assertRaises(ValueError,self.approve,rows(kind='auction'))
 def test_wrong_model(self):self.assertRaises(ValueError,self.approve,rows(title='Ford Escort FYD03'))
 def test_unknown_shipping(self):self.assertRaises(ValueError,self.approve,rows(ship=''))
 def test_unknown_selection(self):self.assertRaises(ValueError,self.approve,selected=['123456789012'])
 def test_duplicate_selection(self):self.assertRaises(ValueError,self.approve,selected=['266591231438']*2)
 def test_preview_ui(self):
  _,_,h=UI(self.d,'csrf').action('capture-market',{'sku':['A'],'as_of':[D],'rows':[rows()]},[]);self.assertIn('capture-approve',h);self.assertFalse(self.d.comps.all())
 def test_store_ui(self):
  _,m,_=UI(self.d,'csrf').action('capture-approve',{'sku':['A'],'as_of':[D],'rows':[rows()],'selected':['266591231438'],'note':['fixture'],'confirmed':['yes']},[]);self.assertIn('Zapisano 1',m)
 def evidence(self,kind,rid,car=None):
  c=car or self.car;return Comp(rid,c.sku,c.match_key(),kind,'' if kind=='sold_price_unknown' else '5','' if kind=='sold_price_unknown' else '2','EUR',D,URL,'manual_product_research','fixture')
 def test_contradiction(self):
  self.d.comps.add_many([self.evidence('sold','r1'),self.evidence('ended_unsold','r2')]);s=self.d.comps.summarize('A',D);self.assertEqual(s['sold']['count'],0);self.assertEqual(set(s['excluded']),{'r1','r2'});self.assertEqual(len(s['conflicts']),1)
 def test_active_then_sold(self):self.assertFalse(evidence_conflicts.conflicts([self.evidence('active','r1'),self.evidence('sold','r2')]))
 def test_unknown_then_known(self):self.assertFalse(evidence_conflicts.conflicts([self.evidence('sold_price_unknown','r1'),self.evidence('sold','r2')]))
 def test_audit_warns(self):
  from app.audit import inspect
  self.d.comps.add_many([self.evidence('sold','r1'),self.evidence('ended_unsold','r2')]);self.assertIn('COMP_CONFLICT_REVIEW',[x['code'] for x in inspect(self.d.catalog.db,self.d.photos)['warnings']])
 def archive(self,n,bad=False):
  p=self.p/f'JARVIS_HOT_WHEELS_EBAY{n:02}_ARCHIVE01_PARTIAL.zip';blob=b'hello';h='0'*64 if bad else sha256(blob).hexdigest()
  with zipfile.ZipFile(p,'w') as z:z.writestr('history.txt',blob);z.writestr('MANIFEST.sha256',h+'  history.txt\n')
  return p
 def test_rotation(self):
  for n in range(1,8):self.archive(n)
  r=archive_rotation.plan(self.p);self.assertEqual(len(r['verified']),5);self.assertEqual(len(r['review_candidates']),2);self.assertFalse(r['deletion_permitted']);self.assertEqual(len(list(self.p.glob('*.zip'))),7)
 def test_rotation_base(self):
  a=self.archive(1);self.archive(2)
  with zipfile.ZipFile(self.p/'JARVIS_HOT_WHEELS_EBAY03_PRZYROST_PARTIAL.zip','w') as z:z.writestr('DELTA.json',json.dumps({'base':a.name}))
  r=archive_rotation.plan(self.p,1);self.assertIn(a.name,r['protected_bases']);self.assertFalse(r['review_candidates'])
 def test_bad_archive(self):self.archive(1);self.archive(2,True);r=archive_rotation.plan(self.p,1);self.assertTrue(r['errors']);self.assertFalse(r['review_candidates'])
