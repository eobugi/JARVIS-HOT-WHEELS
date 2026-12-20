import unittest,json,tempfile,zipfile,hashlib
from pathlib import Path
from app import lot_screen,source_status,acceptance_report,standalone85
from app.ui import Data,UI
DAY='2026-12-07'
ROOT=Path(__file__).resolve().parents[1]
URL='https://www.ebay.de/itm/336797832722'
def row(**kw):
 return dict(url=URL,title='Hot Wheels Konvolut 100 Modellautos',status='live_fixed',price='69.00',shipping='11',checked_on=DAY,source_on=DAY,note='synthetic manual example')|kw
def inspect(**kw):return source_status.inspect(json.dumps([row(**kw)]),DAY)[0]
def archive(p,data):
 with zipfile.ZipFile(p,'w') as z:
  for n,b in data.items():z.writestr(n,b)
  z.writestr('MANIFEST.sha256',''.join(f'{hashlib.sha256(b).hexdigest()}  {n}\n' for n,b in data.items()))
class Quantity81(unittest.TestCase):
 def test_model_cars(self):self.assertEqual(lot_screen.quantity_hint('Hot Wheels 100 Modellautos'),100)
 def test_mixed_brands(self):self.assertIsNone(lot_screen.quantity_hint('Hot Wheels Matchbox 100 Modellautos'))
 def test_over(self):self.assertIsNone(lot_screen.quantity_hint('Hot Wheels über 100 Modellautos'))
 def test_unit_price(self):self.assertIsNone(lot_screen.quantity_hint('Hot Wheels 100 Modellautos Einzelpreis'))
class Source82(unittest.TestCase):
 def test_real_snapshot(self):
  x=source_status.inspect((ROOT/'examples/market_snapshot85.json').read_text(),DAY);self.assertEqual(len(x),3);self.assertTrue(all(not r['review_today'] and not r['sale_confirmed'] and r['unit_hint'] is None for r in x))
 def test_live(self):
  x=inspect();self.assertEqual(x['unit_hint'],'0.80');self.assertTrue(x['review_today']);self.assertFalse(x['auto_save'])
 def test_old(self):self.assertFalse(inspect(checked_on='2026-12-06',source_on='2026-12-06')['review_today'])
 def test_cached(self):self.assertFalse(inspect(status='cached_fixed')['review_today'])
 def test_auction(self):self.assertFalse(inspect(status='live_auction')['review_today'])
 def test_unknown_ship(self):self.assertIsNone(inspect(shipping='')['unit_hint'])
 def test_wrong_date(self):self.assertRaises(ValueError,inspect,source_on='2026-12-06')
 def test_future(self):self.assertRaises(ValueError,inspect,checked_on='2026-12-08')
 def test_unavailable_price(self):self.assertRaises(ValueError,inspect,status='unavailable')
 def test_duplicate(self):self.assertRaises(ValueError,source_status.inspect,json.dumps([row(),row()]),DAY)
 def test_http_action(self):
  with tempfile.TemporaryDirectory() as t:
   d=Data(Path(t)/'db',Path(t)/'photos')
   try:
    ui=UI(d,'token');self.assertIn(b'finder-source-status',ui.page('/finder'));p,m,h=ui.action('finder-source-status',{'snapshot':[json.dumps([row(status='ended_no_bids')])],'as_of':[DAY]},[]);self.assertIn('ended_no_bids',h);self.assertFalse(d.opportunities.all())
   finally:d.close()
class Acceptance83(unittest.TestCase):
 def report(self):
  expected,_=acceptance_report.inputs();return {'device':{'system':'Darwin','architecture':'arm64','release':{'ok':True},'python_supported':True,'swift_present':True,'pillow_smoke':True},'photo_test':{'native_ocr':'executed','reference_match_count':10,'rows':[{'file':r['file'],'expected_candidate':r['code_candidate'],'observed_candidate':r['code_candidate'],'candidate_matches_reference':True} for r in expected]}}
 def test_consistent_not_attested(self):
  r=acceptance_report.assess(json.dumps(self.report()));self.assertEqual(r['status'],'supplied_report_consistent');self.assertFalse(r['attested']);self.assertFalse(r['market_verified'])
 def test_linux(self):
  x=self.report();x['device']['system']='Linux';self.assertEqual(acceptance_report.assess(json.dumps(x))['status'],'review_required')
 def test_count_conflict(self):
  x=self.report();x['photo_test']['reference_match_count']=9;self.assertRaises(ValueError,acceptance_report.assess,json.dumps(x))
 def test_code_conflict(self):
  x=self.report();x['photo_test']['rows'][0]['observed_candidate']='wrong';self.assertRaises(ValueError,acceptance_report.assess,json.dumps(x))
 def test_missing_ocr(self):
  x=self.report();x['photo_test']['native_ocr']='not_run';self.assertEqual(acceptance_report.assess(json.dumps(x))['status'],'review_required')
class Standalone84(unittest.TestCase):
 def test_coverage_and_unpack(self):
  with tempfile.TemporaryDirectory() as t:
   p=Path(t);a=p/'a.zip';b=p/'b.zip';archive(a,{'old':b'x'});archive(b,{'history/old':b'x','new':b'y'});r=standalone85.coverage(a,b);self.assertTrue(r['all_bytes_covered']);self.assertFalse(r['deletion_permitted']);r=standalone85.unpack(b,p/'out');self.assertEqual(r['verified_files'],2);self.assertEqual((p/'out/history/old').read_bytes(),b'x');self.assertTrue(a.exists())
 def test_missing(self):
  with tempfile.TemporaryDirectory() as t:
   p=Path(t);a=p/'a.zip';b=p/'b.zip';archive(a,{'old':b'x'});archive(b,{'new':b'y'});self.assertFalse(standalone85.coverage(a,b)['all_bytes_covered'])
 def test_no_overwrite(self):
  with tempfile.TemporaryDirectory() as t:
   p=Path(t);a=p/'a.zip';archive(a,{'x':b'x'});self.assertRaises(ValueError,standalone85.unpack,a,p)
