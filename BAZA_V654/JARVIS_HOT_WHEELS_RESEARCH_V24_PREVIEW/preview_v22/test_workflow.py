import json,tempfile,unittest
from pathlib import Path
from hashlib import sha256
from preview_v22.matcher import Matcher,evidence
from preview_v22.catalog import merge
from preview_v22.workflow import execute,read_saved
from preview_v17.test_workflow import image,fake
from preview_v17.cli import run_scan

class Matching(unittest.TestCase):
 def test_missing_porsche(self):
  a=Matcher()('W PORSCHE CARRERA',['Porsche 911 Carrera T']);self.assertFalse(a['name']);self.assertEqual(a['status'],'insufficient_identity_evidence');self.assertTrue(a['alternatives'])
 def test_missing_suffix(self):self.assertFalse(evidence('Porsche 911 Carrera T','Porsche 911 Carrera'))
 def test_wrong_year(self):self.assertFalse(evidence('2024 Aston Martin Vantage GT3','2824 ASTOM MARTIN VANTAGE GT3'))
 def test_year_alias(self):self.assertTrue(evidence('2018 Honda Civic Type R','18 Honda Civic Type R'))
 def test_no_wrong_number(self):self.assertFalse(evidence('BMW M4 GT3','BMW M6 GT3'))
 def test_confusable(self):self.assertTrue(evidence('Ferrari F40 Competizione','FEORARI F4O COMPETIZIONE'))
 def test_join(self):self.assertTrue(evidence('Porsche 911 Carrera RS 2.7','Porsche 911 Carrera RS 27'))
 def test_word_error(self):self.assertTrue(evidence('Custom Otto','CUSTOM OTTE'))
 def test_review_only(self):self.assertFalse(Matcher()('Ford GT40',['Ford GT40'])['confirmed'])
 def test_ambiguity(self):self.assertFalse(Matcher()('Ford GT40 Tesla Model Y',['Ford GT40','Tesla Model Y'])['name'])
class Catalog(unittest.TestCase):
 def test_pilot(self):self.assertEqual(len(merge()),145);self.assertEqual(len(merge(pilot=False)),17)
 def test_merge_sources(self):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)/'v.json';p.write_text(json.dumps([{'name':'Ford GT40','source':'one'}]));q=Path(d)/'w.json';q.write_text(json.dumps([{'name':'Ford GT40','source':'two'}]));r=next(x for x in merge([p,q],False) if x['name']=='Ford GT40');self.assertEqual(len(r['sources']),2)
 def test_bad_catalog(self):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)/'v.json';p.write_text('[{"name":"Ford GT40"}]')
   with self.assertRaises(ValueError):merge([p])
class Workflow(unittest.TestCase):
 def setup_source(self,d):
  p=Path(d)/'p.png';p.write_bytes(image());out=Path(d)/'old';r=run_scan([p],out,development=True,recognizer=fake);return p,out/r[0]['folder']
 def test_new(self):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)/'p.png';p.write_bytes(image());r=execute([p],Path(d)/'new',recognizer=fake);self.assertEqual(r['vocabulary'],145);self.assertFalse(r['rows'][0]['native_ocr']);self.assertFalse(r['pricing_approved'])
 def test_replay(self):
  with tempfile.TemporaryDirectory() as d:
   _,folder=self.setup_source(d);old=(folder/'scan.json').read_bytes();out=Path(d)/'new';r=execute([folder],out,replay=True);f=out/r['rows'][0]['folder'];new=json.loads((f/'scan.json').read_text());self.assertEqual(new['raw_ocr'],json.loads(old)['raw_ocr']);self.assertFalse(new['native_ocr']);self.assertEqual(new['processing_metadata']['original_scan_sha256'],sha256(old).hexdigest());self.assertEqual((folder/'scan.json').read_bytes(),old);self.assertIn('Ponowne przeliczenie', (f/'review.html').read_text())
 def test_tamper(self):
  with tempfile.TemporaryDirectory() as d:
   _,folder=self.setup_source(d);p=folder/'scan.json';p.write_bytes(p.read_bytes()+b' ');out=Path(d)/'new'
   with self.assertRaises(ValueError):execute([folder],out,replay=True)
   self.assertFalse(out.exists())
 def test_existing(self):
  with tempfile.TemporaryDirectory() as d:
   p,folder=self.setup_source(d)
   with self.assertRaises(FileExistsError):execute([folder],folder,replay=True)
 def test_context_and_unknown(self):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)/'p.png';p.write_bytes(image());out=Path(d)/'new'
   def rec(parts):
    a=fake(parts);a[0]['lines'].append(dict(text='<script>unknown high</script>',confidence=1,box=[.5,.5,.7,.6]));return a
   r=execute([p],out,recognizer=rec);s=(out/r['rows'][0]['folder']/'review.html').read_text();self.assertIn('Szerszy kontekst',s);self.assertIn('Odczyty bez dopasowania',s);self.assertIn('&lt;script&gt;unknown high&lt;/script&gt;',s);self.assertNotIn('<script>unknown high</script>',s)
if __name__=='__main__':unittest.main()
