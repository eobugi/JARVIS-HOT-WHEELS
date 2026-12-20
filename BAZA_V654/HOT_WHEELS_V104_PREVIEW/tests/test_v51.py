import json,tempfile,unittest,io,hashlib,copy
from pathlib import Path
from PIL import Image,ImageDraw
from test_series import CAT,obs,scan
from test_v46 import SCAN,PHOTO,REF,ROOT
from jarvis_hw import acceptance_v47 as a,holdout_v48 as h,crop_retry_v49 as c,native_retry_v50 as n,retry_compare_v51 as v
from jarvis_hw import transfer
from jarvis_hw.workflow import digest

def fixture(folder):
    p=Path(folder);p.mkdir();im=Image.new('RGB',(100,100),'white');ImageDraw.Draw(im).text((12,12),'Honda',fill='black');b=io.BytesIO();im.save(b,'PNG');blob=b.getvalue();s=scan([obs('HONDA CIVIC',(.1,.1,.4,.15))],digest(blob));files={'source.png':blob,'scan.json':transfer.encoded(s),'review.html':b'<html></html>'}
    for k,b in files.items():(p/k).write_bytes(b)
    (p/'evidence_hashes.json').write_bytes(transfer.encoded({k:digest(b) for k,b in files.items()}));return s,blob

def reference(s,kind='independent_unverified'):
    return dict(schema=h.SCHEMA,source_sha256=s['source_sha256'],width=s['width'],height=s['height'],kind=kind,region_kind='label_reference',reviewer_note='Synthetic fixture',complete_review=True,regions=[dict(id='A',box=[0,0,.5,.5],expected='Honda Civic Type R')])
def response(p):
    return [dict(file=f['file'],lines=[dict(text='Honda Civic Type R',confidence=.9,box=[.1,.2,.9,.8])],error=None) for f in p['files']]
def fake_receipt(s,p,results):
    merged,stats=n.merge(s,p,results);return dict(schema='jarvis-native-retry-v50',plan_sha256=digest(transfer.encoded(p)),original_scan_sha256=digest(transfer.encoded(s)),merged_scan_sha256=digest(transfer.encoded(merged)),results=results,stats=stats,native_execution_claim=False)

class V47(unittest.TestCase):
 @classmethod
 def setUpClass(cls):cls.receipt=a.receipt(SCAN,CAT)
 def test_real_receipt(self):
    self.assertEqual(self.receipt['catalog_keys'],3241);self.assertEqual([x['regions'] for x in self.receipt['reports']],[47,28,28]);self.assertFalse(self.receipt['native_ocr_executed'])
 def test_tile_alias(self):
    s=copy.deepcopy(SCAN)
    for o in s['observations']:o['tile']='original/'+o['tile']
    self.assertEqual(a.normalized(SCAN),a.normalized(s));self.assertTrue(a.compare(self.receipt,a.receipt(s,CAT))['matches'])
 def test_mismatch(self):
    self.assertFalse(a.compare(self.receipt,dict(self.receipt,catalog_sha256='0'*64))['matches']);self.assertFalse(a.compare({}, {})['matches'])
 def test_not_physical(self):
    self.assertFalse(a.compare(self.receipt,self.receipt)['physical_acceptance_verified'])
class V48(unittest.TestCase):
 def test_blind_page(self):
    html=h.make_page(PHOTO);self.assertIn(h.SCHEMA,html);self.assertIn('label_reference',html);self.assertNotIn('package_reference',html);self.assertNotIn('Mad Manga',html)
 def test_known_development(self):
    with tempfile.TemporaryDirectory() as t:
      s,b=fixture(Path(t)/'scan')
      with self.assertRaises(ValueError):h.validate(reference(s),b,{s['source_sha256']})
 def test_bundled_development_exclusion(self):
    self.assertIn(SCAN["source_sha256"],h.known_hashes());self.assertIn(digest(PHOTO),h.known_hashes())
 def test_unknown_reference(self):
    with tempfile.TemporaryDirectory() as t:
      s,b=fixture(Path(t)/'scan');r=reference(s,'synthetic');r['regions'].append(dict(id='B',box=[.6,.6,.8,.8],expected=None));x=h.evaluate(s,b,r,CAT,set());self.assertEqual(x['unknown_labels'],1);self.assertFalse(x['independence_verified']);self.assertEqual(x['comparison']['rescue']['kind'],'synthetic')
 def test_wrong_photo(self):
    with tempfile.TemporaryDirectory() as t:
      s,b=fixture(Path(t)/'scan')
      with self.assertRaises(ValueError):h.validate(reference(s),PHOTO,set())
class V49(unittest.TestCase):
 def test_real_plan(self):
    p=c.plan(SCAN);self.assertTrue(28<=len(p['regions'])<=80);self.assertTrue(all(0<=l<r<=904 and 0<=t<b<=1194 for l,t,r,b in (q['rect'] for q in p['regions'])));self.assertFalse(p['physical_count_confirmed'])
 def test_real_render(self):
    with tempfile.TemporaryDirectory() as t:
      out=Path(t)/'crops';p=c.render(SCAN,PHOTO,out,development_copy=True);self.assertFalse(p['photo_verified_locally']);self.assertEqual(len(p['files']),2*len(p['regions']));self.assertTrue(all(digest((out/f['file']).read_bytes())==f['sha256'] for f in p['files']))
 def test_reject_wrong_photo(self):
    with tempfile.TemporaryDirectory() as t:
      with self.assertRaises(ValueError):c.render(SCAN,PHOTO,Path(t)/'x')
 def test_no_overwrite(self):
    with tempfile.TemporaryDirectory() as t:
      s,b=fixture(Path(t)/'scan');out=Path(t)/'crops';c.render(s,b,out)
      with self.assertRaises(FileExistsError):c.render(s,b,out)
class V50(unittest.TestCase):
 def test_coordinates_and_original_retention(self):
    with tempfile.TemporaryDirectory() as t:
      s,b=fixture(Path(t)/'scan');out=Path(t)/'crops';p=c.render(s,b,out);self.assertEqual(n.verify(s,out),p);m,stats=n.merge(s,p,response(p));self.assertEqual(m['observations'][0],s['observations'][0]);self.assertEqual(stats['added'],len(p['files']));l,t,r,d=p['regions'][0]['rect'];self.assertAlmostEqual(m['observations'][1]['box'][0],(l+.1*(r-l))/100);self.assertFalse(stats['native_ocr_verified_locally'])
 def test_incomplete_and_duplicate(self):
    with tempfile.TemporaryDirectory() as t:
      s,b=fixture(Path(t)/'scan');p=c.render(s,b,Path(t)/'crops');rs=response(p)
      for bad in (rs[:-1],[rs[0]]*len(rs)):
       with self.assertRaises(ValueError):n.merge(s,p,bad)
 def test_tamper(self):
    with tempfile.TemporaryDirectory() as t:
      s,b=fixture(Path(t)/'scan');out=Path(t)/'crops';p=c.render(s,b,out);(out/p['files'][0]['file']).write_bytes(b'changed')
      with self.assertRaises(ValueError):n.verify(s,out)
 def test_crop_error_visible(self):
    with tempfile.TemporaryDirectory() as t:
      s,b=fixture(Path(t)/'scan');p=c.render(s,b,Path(t)/'crops');rs=response(p);rs[0].update(lines=[],error='fixture failure');_,stats=n.merge(s,p,rs);self.assertEqual(len(stats['errors']),1)
class V51(unittest.TestCase):
 def test_end_to_end_fixture(self):
    with tempfile.TemporaryDirectory() as t:
      root=Path(t);s,b=fixture(root/'scan');p=c.render(s,b,root/'crops');receipt=fake_receipt(s,p,response(p));transfer.write_new(root/'receipt.json',receipt);transfer.write_new(root/'ref.json',reference(s,'synthetic'));r=v.execute(root/'scan',root/'crops',root/'receipt.json',CAT,root/'out',root/'ref.json');self.assertFalse(r['native_execution_claim']);self.assertFalse(r['pricing_approved']);self.assertEqual(r['reference_kind'],'synthetic');self.assertTrue((root/'out'/'review.html').is_file());self.assertTrue((root/'out'/'before.json').is_file())
      for line in (root/'out'/'MANIFEST.sha256').read_text().splitlines():
       sha,name=line.split('  ');self.assertEqual(sha,digest((root/'out'/name).read_bytes()))
 def test_reject_receipt_tampering(self):
    with tempfile.TemporaryDirectory() as t:
      root=Path(t);s,b=fixture(root/'scan');p=c.render(s,b,root/'crops');r=fake_receipt(s,p,response(p));r['merged_scan_sha256']='0'*64;transfer.write_new(root/'receipt.json',r)
      with self.assertRaises(ValueError):v.execute(root/'scan',root/'crops',root/'receipt.json',CAT,root/'out')
      self.assertFalse((root/'out').exists())
 def test_explicit_development_photo(self):
    with tempfile.TemporaryDirectory() as t:
      root=Path(t);s,b=fixture(root/"scan");p=c.render(s,b,root/"crops");transfer.write_new(root/"receipt.json",fake_receipt(s,p,response(p)));transfer.write_new(root/"ref.json",reference(s,"synthetic"));(root/"photo.png").write_bytes(b)
      with self.assertRaises(ValueError):v.execute(root/"scan",root/"crops",root/"receipt.json",CAT,root/"out",root/"ref.json",reference_photo=root/"photo.png")
 def test_empty_ocr_no_improvement_claim(self):
    with tempfile.TemporaryDirectory() as t:
      root=Path(t);s,b=fixture(root/'scan');p=c.render(s,b,root/'crops');rs=[dict(file=f['file'],lines=[],error=None) for f in p['files']];transfer.write_new(root/'receipt.json',fake_receipt(s,p,rs));r=v.execute(root/'scan',root/'crops',root/'receipt.json',CAT,root/'out');self.assertEqual(r['stats']['added'],0);self.assertNotIn('after',r);self.assertEqual(r['before_regions'],r['after_regions'])
