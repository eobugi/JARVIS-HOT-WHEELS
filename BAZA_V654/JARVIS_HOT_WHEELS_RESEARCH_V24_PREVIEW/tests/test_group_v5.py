import io,unittest,tempfile,importlib.util
from pathlib import Path
from hashlib import sha256
from unittest.mock import patch
from app.group_photo import layout
from app.group_layout_hint import propose,preview
from app.group_packet import build,read
from app.group_batch_review import batch
from app.ui import Data,UI
from app.research_workbench import manifest

@unittest.skipUnless(importlib.util.find_spec('PIL'),'Pillow missing')
class V5(unittest.TestCase):
    def image(self,color=(160,130,100),blue=True):
        from PIL import Image,ImageDraw
        im=Image.new('RGB',(800,400),color);d=ImageDraw.Draw(im)
        for y in (0,200):
            for x in range(0,800,200):
                d.rectangle((x+3,y+3,x+196,y+196),fill='white')
                if blue:d.rectangle((x+3,y+3,x+196,y+65),fill=(20,90,200))
                d.rectangle((x+15,y+100,x+30,y+115),fill=(x//4,y//2,20))
        f=io.BytesIO();im.save(f,'PNG');return f.getvalue()
    def fake(self,uploads):
        return [dict(observation=dict(r,casting='Toyota Land Cruiser 80' if i==0 else '',series='HW Hot Trucks' if i==0 else ''),text='test',reason='synthetic') for i,r in enumerate(manifest(uploads))]
    def test_hint(self):
        r=propose(self.image());self.assertEqual(r['regions'],8);self.assertFalse(r['confirmed'])
    def test_hint_no_blue(self):
        with self.assertRaises(ValueError):propose(self.image(blue=False))
    def test_preview(self):
        from PIL import Image
        blob=self.image();im=Image.open(io.BytesIO(preview(blob,'4,4')));self.assertEqual(im.size,(800,400));self.assertEqual(im.getpixel((0,100)),(255,221,0))
    def test_boxes(self):
        t='box;0;0;400;500\nbox;500;0;1000;800';m,parts=read(build(self.image(),t));self.assertEqual(len(parts),2);self.assertEqual(m['regions'][1]['box'],[400,0,800,320]);self.assertFalse(m['physical_count_confirmed'])
    def test_overlap(self):
        with self.assertRaises(ValueError):layout('box;0;0;600;600\nbox;500;500;1000;1000',800,400)
    def test_batch(self):
        b=batch([build(self.image(),'2'),build(self.image((170,120,100)),'2')],self.fake);self.assertEqual(b['regions'],4);self.assertEqual(b['unresolved'],2);self.assertFalse(b['physical_count_confirmed']);self.assertIn('powtarzająca się',b['rows'][0]['status'])
    def test_duplicate_source(self):
        im=self.image()
        with self.assertRaises(ValueError):batch([build(im,'2'),build(im,'3')],self.fake)
    def test_batch_limit(self):
        with self.assertRaises(ValueError):batch([],self.fake)
    def test_ui(self):
        with tempfile.TemporaryDirectory() as t:
            d=Data(Path(t)/'db',Path(t)/'photos');ui=UI(d,'x');blob=self.image();text='4,4'
            try:
                path,msg,html=ui.action('work-group-hint',{'layout':[text]},[blob]);self.assertIn('data:image/png;base64,',html);self.assertIn('layout_sha256',html)
                fields={k:[v] for k,v in dict(layout=text,source_sha256=sha256(blob).hexdigest(),layout_sha256=sha256(text.encode()).hexdigest(),confirmed='yes').items()}
                with patch('app.vision_local.native',self.fake):
                    path,msg,html=ui.action('work-group-direct',fields,[blob]);self.assertIn('1 / 8',html);self.assertFalse(d.catalog.all())
                with self.assertRaises(ValueError):ui.action('work-group-direct',dict(fields,layout=['2']),[blob])
                with self.assertRaises(ValueError):ui.action('work-group-direct',fields,[self.image((170,120,100))])
            finally:d.close()
