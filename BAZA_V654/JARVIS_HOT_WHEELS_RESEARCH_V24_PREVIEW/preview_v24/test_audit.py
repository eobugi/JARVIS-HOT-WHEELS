import unittest,tempfile,json
from pathlib import Path
from copy import deepcopy
from preview_v24.audit import compare,page,execute
from preview_v17.test_workflow import image,fake
from preview_v17.cli import run_scan
from preview_v22.workflow import execute as replay
from preview_v22.catalog import merge
from preview_v15.name_match import suggest
from preview_v22.matcher import Matcher
from hashlib import sha256

def label(name,box):return dict(name=name,box=box,text=name,confirmed=False)
def sample(labels):return dict(source_sha256=sha256(image()).hexdigest(),raw_ocr=[],tiles={},vocabulary=[dict(name='Ford GT40')],labels=labels)
class Audit(unittest.TestCase):
 def test_agree(self):
  a=sample([label('Ford GT40',[.1,.1,.3,.2])]);r=compare(a,a);self.assertEqual(r['counts']['agrees'],1);self.assertFalse(r['rows'][0]['confirmed'])
 def test_manual(self):
  a=sample([label('Porsche 911 Carrera T',[.1,.1,.3,.2])]);r=compare(a,sample([]));self.assertEqual(r['counts']['manual_only'],1);self.assertFalse(r['pricing_approved'])
 def test_conflict(self):
  a=sample([label('Ford GT40',[.1,.1,.3,.2])]);b=sample([label('Ford GT',[.1,.1,.3,.2])]);self.assertEqual(compare(a,b)['counts']['name_conflict'],1)
 def test_distinct(self):
  a=sample([label('Ford GT40',[.1,.1,.3,.2]),label('Ford GT40',[.1,.4,.3,.5])]);self.assertEqual(compare(a,a)['counts']['agrees'],2)
 def test_multiple(self):
  a=sample([label('Ford GT40',[.1,.1,.3,.2])]);b=sample([label('Ford GT',[.1,.1,.2,.2]),label('Ford GT',[.2,.1,.3,.2])]);self.assertEqual(compare(a,b)['counts']['position_conflict'],3)
 def test_changed_ocr(self):
  a=sample([]);b=deepcopy(a);b['raw_ocr']=[1]
  with self.assertRaises(ValueError):compare(a,b)
 def test_changed_vocab(self):
  a=sample([]);b=deepcopy(a);b['vocabulary']=[]
  with self.assertRaises(ValueError):compare(a,b)
 def test_escape(self):
  a=sample([label('<script>bad</script>',[.1,.1,.3,.2])]);s=page(image(),compare(a,a));self.assertNotIn('<script>bad</script>',s);self.assertIn('&lt;script&gt;',s)
 def test_reported_text(self):
  names=[r['name'] for r in merge()];m=Matcher()
  for text in ['W PORSCHE CARRERA','ONDA CIVIC TYPER','79 MAZDA SAVANMA RX-7 FC3S','2824 ASTOM MARTIN VANTAGE GT3','FERRARI SFSO STRABALE','23 MERCEDES-SEMZ A-CLASS']:
   self.assertTrue(suggest(text,names)['name']);self.assertFalse(m(text,names)['name'])
 def test_saved_end_to_end(self):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)/'p.png';p.write_bytes(image());old=Path(d)/'old';new=Path(d)/'new';out=Path(d)/'out';a=run_scan([p],old,vocabulary=merge(),recognizer=lambda parts:[dict(file=n,lines=[dict(text="FERRARI F40 COMPETIZIONE",confidence=.9,box=[.1,.2,.3,.25])] if i==0 else []) for i,(n,_,_) in enumerate(parts)]);folder=old/a[0]['folder'];b=replay([folder],new,replay=True);r=execute(folder,new/b['rows'][0]['folder'],out);self.assertEqual(r['counts']['agrees'],1);self.assertTrue((out/'review.html').is_file());self.assertFalse(r['pricing_approved'])
if __name__=='__main__':unittest.main()
