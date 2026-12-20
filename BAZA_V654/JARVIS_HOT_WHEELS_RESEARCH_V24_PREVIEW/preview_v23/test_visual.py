import json,tempfile,unittest,zipfile
from pathlib import Path
from hashlib import sha256
from PIL import Image,ImageDraw
from preview_v23.catalog_import import convert,write
from preview_v23.visual import descriptor,distance,crop,load,compare
from preview_v23.regions import propose
from preview_v23.workflow import execute,report,page
from preview_v17.test_workflow import image,fake
from preview_v17.cli import run_scan
from app.group_photo import open_photo
ROOT=Path(__file__).resolve().parents[1]
class Catalog(unittest.TestCase):
 def test_valid(self):self.assertEqual(len(convert(b'name;source\nFord GT40;catalog\nFord GT40;catalog\nFord GT40;other\n')),2)
 def test_header(self):
  with self.assertRaises(ValueError):convert(b'name\nFord GT40\n')
 def test_source(self):
  with self.assertRaises(ValueError):convert(b'name;source\nFord GT40;\n')
 def test_no_overwrite(self):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)/'a';p.write_bytes(b'name;source\nFord GT40;catalog\n');q=Path(d)/'b';q.write_text('old')
   with self.assertRaises(FileExistsError):write(p,q)
   self.assertEqual(q.read_text(),'old')
class Visual(unittest.TestCase):
 def test_same(self):
  d=descriptor(Image.new('RGB',(90,40),'red'));self.assertEqual(distance(d,d),0)
 def test_different(self):self.assertGreater(distance(descriptor(Image.new('RGB',(90,40),'red')),descriptor(Image.new('RGB',(90,40),'blue'))),0)
 def test_invalid_box(self):
  with self.assertRaises(ValueError):crop(Image.new('RGB',(100,100)),[-.1,0,1,1])
 def test_reference(self):
  p=ROOT/'examples/real_photos/v23_visual_refs.json';rows=json.loads(p.read_text());refs=load(p);r=rows[0];im=crop(open_photo((p.parent/r['file']).read_bytes()),r['box']);a=compare(im,refs);self.assertEqual(a[0]['file'],r['file']);self.assertEqual(a[0]['distance'],0);self.assertFalse(a[0]['confirmed'])
 def test_hash(self):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)/'a.png';p.write_bytes(image());m=Path(d)/'refs.json';m.write_text(json.dumps([dict(file=p.name,name='Ford GT40',source='test',sha256='0'*64,box=[0,0,1,1])]))
   with self.assertRaises(ValueError):load(m)
 def test_path(self):
  with tempfile.TemporaryDirectory() as d:
   m=Path(d)/'refs.json';m.write_text(json.dumps([dict(file='../x.png',name='Ford GT40',source='test',sha256='0'*64,box=[0,0,1,1])]))
   with self.assertRaises(ValueError):load(m)
class Regions(unittest.TestCase):
 def test_blank(self):self.assertEqual(propose(Image.new('RGB',(400,400),'white')),[])
 def test_edges(self):
  im=Image.new('RGB',(400,400),'white');d=ImageDraw.Draw(im);d.rectangle((20,30,110,65),fill='#1460bb');d.rectangle((220,30,310,65),fill='#1460bb');r=propose(im);self.assertEqual(len(r),2);self.assertTrue(all(not x['confirmed'] for x in r))
 def test_real(self):
  with zipfile.ZipFile(ROOT/'preview_v15/HOT_WHEELS_TEST_78.zip') as z:
   for n in z.namelist():
    if n.endswith('.webp'):self.assertTrue(propose(open_photo(z.read(n))))
class Workflow(unittest.TestCase):
 def test_output(self):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)/'a.png';p.write_bytes(image());out=Path(d)/'out';r=execute(p,out);self.assertFalse(r['physical_count_confirmed']);self.assertEqual(r['contexts'],0);self.assertTrue((out/'review.html').is_file());self.assertEqual(json.loads((out/'hashes.json').read_text())['visual.json'],sha256((out/'visual.json').read_bytes()).hexdigest())
 def test_saved(self):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)/'a.png';p.write_bytes(image());old=Path(d)/'old';a=run_scan([p],old,development=True,recognizer=fake);folder=old/a[0]['folder'];before=(folder/'scan.json').read_bytes();out=Path(d)/'out';r=execute(folder,out,ROOT/'examples/real_photos/v23_visual_refs.json',True);self.assertGreater(r['contexts'],0);self.assertEqual(before,(folder/'scan.json').read_bytes());self.assertFalse(json.loads((out/'visual.json').read_text())['pricing_approved'])
 def test_no_overwrite(self):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)/'a.png';p.write_bytes(image());out=Path(d)/'out';out.mkdir();(out/'old').write_text('keep')
   with self.assertRaises(FileExistsError):execute(p,out)
   self.assertEqual((out/'old').read_text(),'keep')
 def test_escape(self):
  b=image();r=report(b);r['label_contexts']=[dict(id='x',box=[.1,.1,.4,.4],ocr_name='<script>',visual_neighbors=[])];self.assertIn('&lt;script&gt;',page(b,r));self.assertNotIn('<script>',page(b,r))
 def test_manual_query(self):
  p=ROOT/'examples/real_photos/v23_visual_refs.json';row=json.loads(p.read_text())[0]
  with tempfile.TemporaryDirectory() as d:
   out=Path(d)/'q';r=execute(p.parent/row['file'],out,p,False,row['box']);a=json.loads((out/'visual.json').read_text());self.assertEqual(r['contexts'],1);self.assertEqual(a['label_contexts'][0]['visual_neighbors'][0]['distance'],0);self.assertFalse(a['label_contexts'][0]['confirmed'])
 def test_manual_requires_reference(self):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)/'a.png';p.write_bytes(image());out=Path(d)/'out'
   with self.assertRaises(ValueError):execute(p,out,query_box=[0,0,1,1])
   self.assertFalse(out.exists())
