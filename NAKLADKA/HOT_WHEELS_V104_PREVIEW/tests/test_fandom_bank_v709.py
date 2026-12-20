import json, os, tempfile, unittest, zipfile
from pathlib import Path
from PIL import Image, ImageDraw
from jarvis_hw import fandom_bank_v709 as m

class TestBank(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root=Path(os.environ['HW_FANDOM_CATALOGS'])
        cls.idx=m.build(root/'JARVIS_HOT_WHEELS_WIKI_KATALOG_V25.zip',root/'JARVIS_HOT_WHEELS_KATALOG_1_64_V26.zip',['Mercedes-Benz 500 E','Audi 90 quattro'])
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.p=Path(self.tmp.name)
        im=Image.new('RGB',(100,50),'white');d=ImageDraw.Draw(im);d.rectangle((10,15,80,30),fill='red');d.ellipse((18,24,30,36),fill='black');d.ellipse((60,24,72,36),fill='black');im.save(self.p/'a.png');im.save(self.p/'b.webp',lossless=True)
        self.page=m.shortlist(self.idx,'Audi 90 quattro')[0]
        self.item=dict(page_id=self.page['page_id'],file='a.png',image_source='synthetic local fixture',author='test generator',rights_basis='original synthetic fixture',rights_evidence='generated in test')
    def reg(self):return m.import_images(self.idx,[self.item],self.p)
    def reviewed(self, reg):
        r=reg['rows'][0];return m.review(reg,[dict(page_id=r['page_id'],sha256=r['sha256'],reviewer='test operator',review_note='synthetic only',rights_reviewed=True,model_reviewed=True)])
    def test_real_catalog(self):
        from collections import Counter
        self.assertEqual(len(self.idx['rows']),6645)
        self.assertEqual(Counter(r['scope'] for r in self.idx['rows']),{'eligible':3682,'review_unknown_scale':1670,'review_mixed_scale':1,'excluded_type':1020,'excluded_scale':272})
    def test_collisions(self):
        rows=m.shortlist(self.idx,'Mercedes-Benz 500 E');self.assertEqual({r['scope'] for r in rows},{'review_unknown_scale','excluded_scale'});self.assertEqual(len({r['page_id'] for r in rows}),2);self.assertTrue(all(r['priority'] for r in rows))
    def test_import_default_unreviewed(self):
        r=self.reg()['rows'][0];self.assertFalse(r['model_reviewed']);self.assertFalse(r['rights_reviewed']);self.assertFalse(r['variant_reviewed']);self.assertIsNone(r['variant'])
    def test_rights_required(self):
        with self.assertRaises(ValueError):m.import_images(self.idx,[dict(self.item,rights_evidence='')],self.p)
    def test_no_traversal(self):
        with self.assertRaises(ValueError):m.import_images(self.idx,[dict(self.item,file='../a.png')],self.p)
    def test_duplicate_pixels(self):
        with self.assertRaises(ValueError):m.import_images(self.idx,[self.item,dict(self.item,file='b.webp')],self.p)
    def test_scope(self):
        rows=m.shortlist(self.idx,'Mercedes-Benz 500 E');out=next(r for r in rows if r['scope']=='excluded_scale');unknown=next(r for r in rows if r['scope']=='review_unknown_scale')
        with self.assertRaises(ValueError):m.import_images(self.idx,[dict(self.item,page_id=out['page_id'])],self.p)
        reg=self.reviewed(m.import_images(self.idx,[dict(self.item,page_id=unknown['page_id'])],self.p));self.assertEqual(m.provisional_bank(reg,self.p,[unknown['page_id']]),[])
    def test_unreviewed_export_empty(self):self.assertEqual(m.provisional_bank(self.reg(),self.p,[self.page['page_id']]),[])
    def test_review_and_export(self):
        original=self.reg();reg=self.reviewed(original);self.assertFalse(original['rows'][0]['model_reviewed']);bank=m.provisional_bank(reg,self.p,[self.page['page_id']]);self.assertEqual(len(bank),1);self.assertFalse(bank[0]['reviewed']);self.assertFalse(reg['rows'][0]['variant_reviewed'])
        from jarvis_hw.review_v454 import load_bank
        actual=load_bank(json.dumps(bank));self.assertEqual(actual[0]['image'],(self.p/'a.png').read_bytes());self.assertFalse(actual[0]['reviewed'])
    def test_exclude(self):
        reg=self.reviewed(self.reg());self.assertEqual(m.provisional_bank(reg,self.p,[self.page['page_id']],[reg['rows'][0]['sha256']]),[])
    def test_tamper(self):
        reg=self.reviewed(self.reg());Image.new('RGB',(100,50),'black').save(self.p/'a.png')
        with self.assertRaises(ValueError):m.provisional_bank(reg,self.p,[self.page['page_id']])
    def test_review_wrong_hash(self):
        with self.assertRaises(ValueError):m.review(self.reg(),[dict(page_id=self.page['page_id'],sha256='wrong')])
    def test_no_overwrite(self):
        p=self.p/'out.json';m.write_new(p,{'x':1})
        with self.assertRaises(FileExistsError):m.write_new(p,{'x':2})
        self.assertEqual(json.loads(p.read_text()),{'x':1})
