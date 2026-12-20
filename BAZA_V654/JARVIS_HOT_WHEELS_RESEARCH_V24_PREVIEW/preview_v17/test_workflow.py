import unittest,tempfile,json,zipfile,io,csv
from pathlib import Path
from PIL import Image
from hashlib import sha256
from preview_v17.vocabulary import build,valid_name
from preview_v17.scan import analyze,validate
from preview_v17.review import template,decisions,page,visual,manual_rows
from preview_v17.research import queue,csv_bytes
from preview_v17.cli import run_scan,run_review
ROOT=Path(__file__).resolve().parents[1]

def image():
    f=io.BytesIO();Image.new('RGB',(640,480),'white').save(f,'PNG');return f.getvalue()
def fake(parts):
    return [dict(file=n,lines=[dict(text='FORD GT40',confidence=.9,box=[.1,.2,.3,.25]),dict(text='<script>unknown</script>',confidence=.3,box=[.2,.6,.4,.65])] if i==0 else []) for i,(n,_,_) in enumerate(parts)]
def vocab():return [{'name':'Ford GT40','sources':[{'kind':'test'}]}]
def data():return analyze(image(),vocab(),fake)
def decision(r,decision='accept',name='Ford GT40',note='Odczyt ze zdjęcia'):
    return 'id;decision;name;note\n'+r['labels'][0]['id']+';'+decision+';'+name+';'+note+'\n'
class Vocabulary(unittest.TestCase):
    def test_default_no_development(self):self.assertFalse(any(s['kind']=='development_v15' for r in build() for s in r['sources']))
    def test_explicit_development(self):self.assertGreater(len(build(include_development=True)),len(build()))
    def test_provenance(self):self.assertTrue(all(r['sources'] for r in build()))
    def test_user_source(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'v.json';p.write_text(json.dumps([{'name':'Example Car 100','source':'test note'}]));r=next(x for x in build(p) if x['name']=='Example Car 100');self.assertEqual(r['sources'][0]['sha256'],sha256(p.read_bytes()).hexdigest())
    def test_bad_name(self):
        with self.assertRaises(ValueError):valid_name('bad\nname')
    def test_missing_source(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'v.json';p.write_text('[{"name":"Example Car"}]')
            with self.assertRaises(ValueError):build(p)
class Scan(unittest.TestCase):
    def test_raw_and_unknown(self):
        r=data();self.assertEqual(len(r['labels']),1);self.assertEqual(len(r['observations']),2);self.assertFalse(r['native_ocr']);self.assertFalse(r['physical_count_confirmed'])
    def test_missing_tile(self):
        with self.assertRaises(ValueError):analyze(image(),vocab(),lambda p:fake(p)[:-1])
    def test_duplicate_tile(self):
        with self.assertRaises(ValueError):validate([dict(file='a',lines=[])]*2,{'a':(0,0,1,1),'b':(0,0,1,1)})
    def test_native_error(self):
        with self.assertRaises(RuntimeError):validate([dict(file='a',error='failed')],{'a':(0,0,1,1)})
    def test_bad_coordinates(self):
        with self.assertRaises(ValueError):validate([dict(file='a',lines=[dict(text='hi',confidence=.8,box=[0,0,2,1])])],{'a':(0,0,1,1)})
    def test_real_photos(self):
        with zipfile.ZipFile(ROOT/'preview_v15/HOT_WHEELS_TEST_78.zip') as z:
            for x in json.loads(z.read('reference.json')):
                b=z.read(x['file']);r=analyze(b,vocab(),lambda parts:[dict(file=n,lines=[]) for n,_,_ in parts]);self.assertEqual(r['source_sha256'],x['sha256']);self.assertEqual(len(r['tiles']),5);self.assertFalse(r['native_ocr'])
class Review(unittest.TestCase):
    def test_pending(self):self.assertFalse(decisions(data(),template(data()))[0]['name_reviewed'])
    def test_accept(self):
        r=data();x=decisions(r,decision(r))[0];self.assertTrue(x['name_reviewed']);self.assertFalse(x['variant_confirmed'])
    def test_wrong_accept(self):
        r=data()
        with self.assertRaises(ValueError):decisions(r,decision(r,name='Ford GT'))
    def test_correct(self):
        r=data();self.assertEqual(decisions(r,decision(r,'correct','Ford GT'))[0]['name'],'Ford GT')
    def test_note_required(self):
        r=data()
        with self.assertRaises(ValueError):decisions(r,decision(r,note=''))
    def test_missing_row(self):
        with self.assertRaises(ValueError):decisions(data(),'id;decision;name;note\n')
    def test_visual_and_escape(self):
        r=data();s=page(r,image());self.assertNotIn('<script>unknown</script>',s);self.assertIn('&lt;script&gt;unknown',s);self.assertTrue(visual(r,image()).startswith(b'\xff\xd8'))
    def test_manual_missing(self):
        r=data();x=manual_rows(r,'left;top;right;bottom;name;note\n100;200;300;400;Ford GT40;Odczyt ręczny\n');self.assertEqual(len(queue(x)),1);self.assertFalse(x[0]['physical_count_confirmed'])
    def test_bad_manual_box(self):
        with self.assertRaises(ValueError):manual_rows(data(),'left;top;right;bottom;name;note\n100;200;300;1100;Ford GT40;Odczyt ręczny\n')
    def test_wrong_image(self):
        with self.assertRaises(ValueError):page(data(),image()+b'changed')
class Research(unittest.TestCase):
    def test_reviewed_links(self):
        r=data();q=queue(decisions(r,decision(r)));self.assertIn('LH_Sold=1',q[0]['sold']);self.assertEqual(q[0]['price'],'');self.assertIn(b'Hot+Wheels+Ford+GT40',csv_bytes(q))
    def test_unreviewed_excluded(self):self.assertEqual(queue(decisions(data(),template(data()))),[])
    def test_variant_refused(self):
        r=data();x=decisions(r,decision(r));x[0]['variant_confirmed']=True
        with self.assertRaises(ValueError):queue(x)
class Workflow(unittest.TestCase):
    def test_end_to_end(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'photo.png';p.write_bytes(image());out=Path(d)/'out';s=run_scan([p],out,development=True,recognizer=fake);folder=out/s[0]['folder'];r=json.loads((folder/'scan.json').read_text());self.assertEqual(r['labels'][0]['name'],'Ford GT40');(folder/'review.csv').write_text(decision(r));self.assertEqual(run_review(folder)['reviewed_names'],1);self.assertTrue((folder/'research/search.csv').is_file());self.assertFalse(r['native_ocr'])
            with self.assertRaises(FileExistsError):run_review(folder)
            with self.assertRaises(FileExistsError):run_scan([p],out,recognizer=fake)
    def test_duplicate_and_rollback(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'photo.png';p.write_bytes(image());out=Path(d)/'out'
            with self.assertRaises(ValueError):run_scan([p,p],out,recognizer=fake)
            self.assertFalse(out.exists())
    def test_evidence_tamper(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'photo.png';p.write_bytes(image());out=Path(d)/'out';s=run_scan([p],out,development=True,recognizer=fake);folder=out/s[0]['folder'];(folder/'scan.json').write_text((folder/'scan.json').read_text()+' ')
            with self.assertRaises(ValueError):run_review(folder)
            self.assertFalse((folder/'research').exists())
    def test_failure_no_partial_output(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'photo.png';p.write_bytes(image());out=Path(d)/'out'
            with self.assertRaises(ValueError):run_scan([p],out,recognizer=lambda p:[])
            self.assertFalse(out.exists())
if __name__=='__main__':unittest.main()
