import unittest,tempfile,io,csv,zipfile,json,hashlib
from pathlib import Path
from urllib.parse import urlsplit,parse_qs
from app import collection_finder as f, project_restore as p, browser_capture
from app.ui import Data, UI
DAY='2026-12-07'; OLD='2026-11-07'; URL='https://www.ebay.de/itm/227524542067'
def tsv(*rows):
    b=io.StringIO();w=csv.writer(b,delimiter='\t');w.writerow(browser_capture.HEADER);w.writerows(rows);return b.getvalue()
def row(title='Hot Wheels Konvolut 100 Stück OVP',price='69.99',ship='10',kind='fixed',day=DAY,url=URL):return (url,title,kind,price,ship,day)
def sha(b):return hashlib.sha256(b).hexdigest()
def manifest(entries):return ''.join(f'{sha(v)}  {k}\n' for k,v in sorted(entries.items())).encode()
def archive(path,entries,name):
    with zipfile.ZipFile(path,'w') as z:
        for k,v in entries.items():z.writestr(k,v)
        z.writestr(name,manifest(entries))
class Finder80(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.root=Path(t.name);self.d=Data(self.root/'db',self.root/'photos');self.addCleanup(self.d.close)
    def test_links(self):
        x=f.links('sealed','250','100 Stück');self.assertEqual(len(x),5);self.assertEqual(parse_qs(urlsplit(x[0]['url']).query)['_udhi'],['250.00']);self.assertIn('100 Stück',x[0]['query'])
    def test_profiles(self):
        self.assertIn('Real Riders',str(f.links('premium')));self.assertIn('lose',str(f.links('loose')))
    def test_invalid_profile(self):self.assertRaises(ValueError,f.links,'invalid')
    def test_rank(self):
        x=f.screen(tsv(row(),row(price='150',url='https://www.ebay.de/itm/123456789012')),DAY,'1',50,7);self.assertEqual(x[0]['unit_hint'],'0.80');self.assertEqual(x[0]['priority'],'review_first');self.assertFalse(x[0]['verified']);self.assertEqual(x[1]['priority'],'check_or_skip')
    def test_stale(self):self.assertIn('Stara obserwacja',f.screen(tsv(row(day=OLD)),DAY,'2',50,7)[0]['reasons'])
    def test_auction(self):self.assertIsNone(f.screen(tsv(row(kind='auction')),DAY,'2',50,7)[0]['unit_hint'])
    def test_unknown_qty(self):self.assertIsNone(f.screen(tsv(row(title='Hot Wheels über 100 Modellautos Konvolut')),DAY,'2',50,7)[0]['quantity_hint'])
    def test_piece_price(self):
        x=f.screen(tsv(row(title='Hot Wheels 100 Stück Einzelpreis')),DAY,'2',50,7)[0];self.assertIsNone(x['unit_hint']);self.assertEqual(x['priority'],'check_or_skip')
    def test_small(self):self.assertIn('Za mała kolekcja',f.screen(tsv(row(title='Hot Wheels 25 Stück')),DAY,'10',50,7)[0]['reasons'])
    def test_missing_shipping(self):self.assertIsNone(f.screen(tsv(row(ship='')),DAY,'2',50,7)[0]['unit_hint'])
    def test_questions(self):
        x=f.seller_questions(True,False,True,False,True);self.assertNotIn('Wie viele',x);self.assertIn('beschädigte',x);self.assertIn('Versandkosten',x);self.assertIn('Abholung',x);self.assertNotIn('Fotos aller',x)
    def test_no_questions(self):self.assertRaises(ValueError,f.seller_questions,True,True,True,True,False)
    def test_save(self):
        self.assertEqual(f.save_selected(self.d.opportunities,tsv(row()),DAY,URL.split('/')[-1],105,'11',True),1);lot=self.d.opportunities.all()[0];self.assertEqual(lot.quantity,105);self.assertEqual(lot.purchase,'69.99');self.assertEqual(lot.inbound,'11.00');self.assertFalse(lot.items);self.assertFalse(self.d.catalog.all())
    def test_save_no_approval(self):self.assertRaises(ValueError,f.save_selected,self.d.opportunities,tsv(row()),DAY,URL.split('/')[-1],100,'11',False)
    def test_save_auction(self):self.assertRaises(ValueError,f.save_selected,self.d.opportunities,tsv(row(kind='auction')),DAY,URL.split('/')[-1],100,'11',True)
    def test_save_piece_price(self):self.assertRaises(ValueError,f.save_selected,self.d.opportunities,tsv(row(title='Hot Wheels 100 Stück Einzelpreis')),DAY,URL.split('/')[-1],100,'11',True)
    def test_save_duplicate(self):
        args=(self.d.opportunities,tsv(row()),DAY,URL.split('/')[-1],100,'11',True);f.save_selected(*args);self.assertRaises(ValueError,f.save_selected,*args)
    def test_ui(self):
        ui=UI(self.d,'token');self.assertIn(b'Szukaj kolekcji',ui.page('/finder'));path,msg,html=ui.action('finder-screen',{'rows':[tsv(row())],'as_of':[DAY],'max_unit':['2'],'min_qty':['50'],'max_age':['7']},[]);self.assertEqual(path,'/finder');self.assertIn('finder-save',html);self.assertIn('0.80',html)
    def archives(self,wrong=False):
        b=self.root/'base.zip';d=self.root/'delta.zip';old={'a':b'original','nested/p':b'keep'};new={'a':b'new','nested/new':b'new file'};archive(b,old,'MANIFEST.sha256');meta={'base':b.name,'base_sha256':p.digest_file(b) if not wrong else 'x','base_manifest_entries':2,'merged_manifest_entries':3,'cumulative':True,'checkpoint':'EBAYTEST'};archive(d,{'DELTA.json':json.dumps(meta).encode(),'MERGED_MANIFEST.sha256':manifest({**old,**new}),**{'payload/'+k:v for k,v in new.items()}},'DELTA_MANIFEST.sha256');return b,d
    def test_restore(self):
        b,d=self.archives();dest=self.root/'restored';x=p.restore(b,d,dest);self.assertEqual(x['verified_files'],3);self.assertEqual((dest/'a').read_bytes(),b'new');self.assertEqual((dest/'nested/p').read_bytes(),b'keep');self.assertFalse(x['activated']);self.assertTrue(b.exists())
    def test_restore_wrong_base(self):
        b,d=self.archives(True);dest=self.root/'restored';self.assertRaises(ValueError,p.restore,b,d,dest);self.assertFalse(dest.exists())
    def test_restore_existing(self):
        b,d=self.archives();self.assertRaises(ValueError,p.restore,b,d,self.root)
    def test_restore_zip_traversal(self):
        b=self.root/'bad.zip';archive(b,{'../bad':b'x'},'MANIFEST.sha256');
        with zipfile.ZipFile(b) as z:self.assertRaises(ValueError,p.check,z,'MANIFEST.sha256')
    def test_restore_corrupt_manifest(self):
        b=self.root/'bad.zip';
        with zipfile.ZipFile(b,'w') as z:z.writestr('x',b'x');z.writestr('MANIFEST.sha256',manifest({'x':b'y'}))
        with zipfile.ZipFile(b) as z:self.assertRaises(ValueError,p.check,z,'MANIFEST.sha256')
