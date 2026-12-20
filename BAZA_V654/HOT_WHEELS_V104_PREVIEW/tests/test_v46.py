import json,tempfile,unittest,hashlib
from pathlib import Path
from collections import Counter
from test_series import CAT,CATALOG,obs,scan
from jarvis_hw import label_reference,label_groups,rescue,replay_v46
from jarvis_hw.evidence import FLAGS
from jarvis_hw.transfer import verify_packet
from jarvis_hw.rank import key
ROOT=Path(__file__).resolve().parents[1]/'real_v42'
PACKET=json.loads((ROOT/'ocr_packet.json').read_text());SCAN=verify_packet(PACKET);REF=json.loads((ROOT/'reference.json').read_text());PHOTO=(ROOT/'photo.webp').read_bytes()
class V42(unittest.TestCase):
 def test_actual_reference(self):
    self.assertEqual(len(label_reference.validate(REF,SCAN,PHOTO)['rows']),32)
    self.assertNotEqual(hashlib.sha256(PHOTO).hexdigest(),SCAN['source_sha256'])
 def test_bad_photo(self):
    with self.assertRaises(ValueError):label_reference.validate(REF,SCAN,b'wrong')
 def test_bad_source(self):
    with self.assertRaises(ValueError):label_reference.validate(dict(REF,source_sha256='0'*64),SCAN,PHOTO)
 def test_duplicate_reference(self):
    with self.assertRaises(ValueError):label_reference.validate(dict(REF,rows=REF['rows']+[REF['rows'][0]]),SCAN,PHOTO)
class V43(unittest.TestCase):
 def test_actual_grouping(self):
    g,u=label_groups.group(SCAN);self.assertEqual(len(g),28);ids=[o['id'] for _,_,os in g for o in os]+[o['id'] for o in u];self.assertEqual(len(ids),len(set(ids)));self.assertEqual(len(ids),len(SCAN['observations']))
 def test_distorted_read(self):
    g,u=label_groups.group(scan([obs('FERBARI 3US GTE4',(.1,.1,.4,.12)),obs('FEARART 35S STE4',(.11,.101,.39,.12),tile='b')]));self.assertEqual(len(g),1)
 def test_neighbors(self):
    g,u=label_groups.group(scan([obs('Honda Civic',(.1,.1,.4,.12)),obs('Honda Civic',(.1,.14,.4,.16)),obs('Honda Civic',(.5,.1,.8,.12))]));self.assertEqual(len(g),3)
 def test_vertical_generic_and_low(self):
    g,u=label_groups.group(scan([obs('STARTING CRID',(.1,.1,.11,.4)),obs('BATMAN'),obs('Honda Civic',confidence=.3)]));self.assertEqual(len(g),0);self.assertEqual(len(u),3)
class V44(unittest.TestCase):
 @classmethod
 def setUpClass(cls):cls.res=rescue.Rescue(CATALOG)
 def test_mad_manga(self):
    r=self.res.combine([dict(obs('MAD MARCA'),id='a')]);self.assertEqual(r['candidates'][0]['name'],'Mad Manga');self.assertEqual(r['status'],'weak_evidence')
 def test_buick_corroboration(self):
    r=self.res.combine([dict(obs('37 BORCK REGAL CNI'),id='a'),dict(obs('IEGAL GNX',tile='b'),id='b')]);self.assertEqual(r['candidates'][0]['name'],"'87 Buick Regal GNX");self.assertEqual(r['status'],'weak_evidence');self.assertTrue(any(x.get('method')=='corroborated_ocr_rescue' for x in r['candidates'][0]['evidence']))
 def test_duplicate_not_corroboration(self):
    a=dict(obs('37 BORCK REGAL CNI'),id='a');self.assertFalse(self.res.corroborated([a,dict(a,id='b',tile='b')]))
 def test_no_generic_or_scope_bypass(self):
    self.assertFalse(self.res.combine([dict(obs('BATMAN'),id='a')])['candidates']);r=self.res.combine([dict(obs('Ferrari SF90 Stradale'),id='a')]);self.assertEqual(r['status'],'scope_review');self.assertFalse(r['candidates'])
 def test_no_confirmation(self):
    r=self.res.combine([dict(obs('MAD MARCA'),id='a')]);self.assertTrue(all(r[k] is False for k in FLAGS));self.assertFalse(r['confirmed']);self.assertLess(r['candidates'][0]['score'],.86)
 def test_exact_unchanged(self):
    r=self.res.combine([dict(obs('2018 Honda Civic Type R'),id='a')]);self.assertEqual(r['candidates'][0]['name'],'2018 Honda Civic Type R');self.assertEqual(r['status'],'ambiguous')
class V45(unittest.TestCase):
 @classmethod
 def setUpClass(cls):cls.cat,cls.base,cls.group,cls.new=replay_v46.run(SCAN,CAT)
 def test_actual_baseline_matches_mac(self):
    self.assertEqual(len(self.base['rows']),47);self.assertEqual(len(self.base['unassigned']),72);self.assertEqual(Counter(x['status'] for x in self.base['rows']),{'manual_review':5,'weak_evidence':8,'no_candidate':30,'ambiguous':3,'scope_review':1})
 def test_real_comparison(self):
    old=label_reference.compare(self.base,REF,self.cat);new=label_reference.compare(self.new,REF,self.cat);self.assertEqual(old['summary']['eligible']['top1'],12);self.assertEqual(new['summary']['eligible']['top1'],17);self.assertEqual(new['summary']['eligible']['top3'],20);self.assertFalse(new['independence_verified'])
 def test_scope_separate(self):
    new=label_reference.compare(self.new,REF,self.cat);self.assertEqual(new['summary']['excluded']['labels'],4);self.assertEqual(new['summary']['excluded']['top1'],2)
 def test_unmatched_accounting(self):
    new=label_reference.compare(self.new,REF,self.cat);self.assertEqual(len(new['unmatched_regions'])+sum(len(d['regions']) for d in new['details']),len(self.new['rows']))
class V46(unittest.TestCase):
 def test_actual_end_to_end(self):
    with tempfile.TemporaryDirectory() as t:
      out=Path(t)/'output';r=replay_v46.execute(CAT,out,packet=ROOT/'ocr_packet.json',photo=ROOT/'photo.webp',reference=ROOT/'reference.json');self.assertFalse(r['photo_hash_verified']);self.assertFalse(r['native_ocr_executed']);self.assertTrue((out/'review.html').exists());self.assertEqual(r['comparison']['rescue']['summary']['eligible']['top1'],17)
      for line in (out/'MANIFEST.sha256').read_text().splitlines():
       h,n=line.split('  ');self.assertEqual(hashlib.sha256((out/n).read_bytes()).hexdigest(),h)
      with self.assertRaises(FileExistsError):replay_v46.execute(CAT,out,packet=ROOT/'ocr_packet.json')
 def test_unverified_photo_rejected(self):
    with tempfile.TemporaryDirectory() as t:
      with self.assertRaises(ValueError):replay_v46.execute(CAT,Path(t)/'out',packet=ROOT/'ocr_packet.json',photo=ROOT/'photo.webp')
 def test_reference_needs_image(self):
    with tempfile.TemporaryDirectory() as t:
      with self.assertRaises(ValueError):replay_v46.execute(CAT,Path(t)/'out',packet=ROOT/'ocr_packet.json',reference=ROOT/'reference.json')
 def test_no_input(self):
    with self.assertRaises(ValueError):replay_v46.execute(CAT,'unused')
