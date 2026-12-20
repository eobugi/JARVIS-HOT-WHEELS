"""New adapter tests only; historical audits are not rerun."""
import copy, io, json, os, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image
from jarvis_hw import photo_recognition_v705 as p

E=Path(os.environ.get('HW_V705_EVIDENCE','/nonexistent'))
PHOTO=Path(os.environ.get('HW_V705_PHOTO','/nonexistent'))
ROOT=Path(__file__).resolve().parents[2]
CAT=ROOT/'KATALOGI/JARVIS_HOT_WHEELS_KATALOG_1_64_V26.zip'
V25=ROOT/'KATALOGI/JARVIS_HOT_WHEELS_WIKI_KATALOG_V25.zip'
REF=ROOT/'JARVIS_HOT_WHEELS_RESEARCH_V24_PREVIEW/examples/real_photos/variant_references.json'
ANCHOR='806297fa6e837c923206bfdeba28b4c581bd54ad3865ee3d63b6d5bc2c90bfb2'

class Geometry(unittest.TestCase):
    def test_assignment(self):
        c=[{'box':[0,0,.5,1]},{'box':[.5,0,1,1]}]
        self.assertEqual(p.locate([.1,.1,.2,.2],c),(0,'unique_overlap'))
        self.assertEqual(p.locate([.4,.1,.6,.2],c),(None,'ambiguous'))
        self.assertEqual(p.locate([.1,.1,.2,.2],[]),(None,'outside'))
        with self.assertRaises(ValueError): p.locate([0,0,2,1],c)
    def test_overlap(self):
        c=[{'box':[0,0,.8,1]},{'box':[.2,0,1,1]}]
        self.assertEqual(p.locate([.3,.1,.4,.2],c),(None,'ambiguous'))
    def test_exif(self):
        im=Image.new('RGB',(100,150)); exif=im.getexif();exif[274]=6
        b=io.BytesIO();im.save(b,'JPEG',exif=exif)
        oriented,orientation=p.image_info(b.getvalue())
        self.assertEqual((oriented.size,orientation),((150,100),6))

@unittest.skipUnless(E.is_dir() and PHOTO.is_file(),'Supply the preserved development evidence explicitly')
class Integration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d,cls.h=p.replay_desk(E,PHOTO,ANCHOR)
        cls.a,cls.r=p.build(cls.d,cls.h,PHOTO,CAT,REF)
    def test_anchor(self):
        with self.assertRaises(ValueError): p.replay_desk(E,PHOTO,'0'*64)
    def test_photo_mismatch(self):
        with tempfile.TemporaryDirectory() as td:
            q=Path(td)/'wrong.jpg'; Image.new('RGB',(1608,1194)).save(q)
            with self.assertRaises(ValueError): p.replay_desk(E,q,ANCHOR)
    def test_no_lost_or_duplicated_ocr(self):
        ids=[o['id'] for row in self.d['rows'] for o in row['observations']]
        assigned=[o['id'] for c in self.a['cards'] for o in c['observations']]+[o['id'] for o in self.a['unassigned']]
        self.assertEqual(sorted(ids),sorted(assigned));self.assertEqual(len(set(assigned)),len(assigned))
    def test_preserved_suggestions_and_no_variant_approval(self):
        initial={x['name'] for r in self.d['rows'] for x in r['candidates']}
        actual={x for c in self.a['cards'] for x in c['name_review']['candidates']}
        self.assertEqual(initial,actual); self.assertEqual(len(self.a['cards']),9)
        self.assertTrue(all(not v['variant_confirmed'] for c in self.a['cards'] for v in c['variant_options']))
        self.assertTrue(all(self.a[k] is False for k in p.FLAGS))
    def test_tesseract_does_not_override_apple(self):
        a=copy.deepcopy(self.a); first=a['cards'][0]; b=first['pixel_box']; old=copy.deepcopy(first['name_review'])
        p.supplement(a,PHOTO,V25,CAT,scanner=lambda _: [{'reads':[{'band':0,'box':b,'text':'Dino 206 GT','variant':'fixture'}]}])
        self.assertEqual(first['name_review'],old); self.assertEqual(len(first['supplemental']),1)
    def test_report_and_panels(self):
        with tempfile.TemporaryDirectory() as td:
            out=Path(td)/'review'; receipt=p.export_review(ROOT,out,PHOTO,self.d,self.h,self.a,self.r,9,provenance='historical_partial_replay')
            self.assertEqual(receipt['variant_panel'],'review_only')
            self.assertIn('JARVIS V429',(out/'text_review.html').read_text())
            self.assertIn('JARVIS V379',(out/'variant_review.html').read_text())
            self.assertFalse(receipt['variant_confirmed'])
    def test_tampered_report(self):
        r=copy.deepcopy(self.r);r['rows'][0]['candidates']=['invented']
        with tempfile.TemporaryDirectory() as td:
            with self.assertRaises(ValueError):p.export_review(ROOT,Path(td)/'x',PHOTO,self.d,self.h,self.a,r,9,provenance='historical_partial_replay')
    def test_retry_rejects_other_photo(self):
        with patch.object(p,'read_saved',return_value=({'source_sha256':'0'*64,'width':1608,'height':1194},b'')):
            with self.assertRaises(ValueError):p.retry_existing(self.a,'fake',CAT,'swift','session')
    def test_retry_keeps_separate_contract(self):
        scan={'source_sha256':self.a['source_sha256'],'width':1608,'height':1194}
        with patch.object(p,'read_saved',return_value=(scan,b'')),patch.object(p.retry,'run',return_value={'fixture':True}) as run:
            result=p.retry_existing(self.a,'saved',CAT,'swift','session')
        run.assert_called_once(); self.assertFalse(result['automatic_merge'])

if __name__=='__main__':unittest.main()
