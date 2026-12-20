import io,json,tempfile,unittest,importlib.util
from pathlib import Path
from zipfile import ZipFile
from dataclasses import replace
from app.group_photo import layout,split
from app.group_packet import build,read
from app.group_review import review
from app.group_search import sheet,csv_bytes
from app.research_workbench import manifest
from app.portfolio_purchase import plan
from app.product_research_review import reviewed,export_report
from app.profit import Costs
from app.catalog import Car
from app.ui import Data,UI
from test_research_portfolio import real_scope,DAY
@unittest.skipUnless(importlib.util.find_spec('PIL'),'Pillow not installed')
class GroupTest(unittest.TestCase):
    def setUp(self):
        from PIL import Image,ImageDraw
        im=Image.new('RGB',(800,400),'white');d=ImageDraw.Draw(im)
        for i,col in enumerate(('red','green','blue','yellow','orange','purple','brown','black')):
            x=i%4*200;y=i//4*200;d.rectangle((x+10,y+10,x+180,y+180),fill=col)
        f=io.BytesIO();im.save(f,'PNG');self.blob=f.getvalue();self.layout='4;0;0;1000;500\n4;0;500;1000;1000';self.packet=build(self.blob,self.layout)
    def fake(self,uploads):
        return [dict(observation=dict(r,casting='Toyota Land Cruiser 80' if i%2==0 else '',series='HW Hot Trucks' if i%2==0 else ''),text='synthetic OCR',reason='test candidate') for i,r in enumerate(manifest(uploads))]
    def test_grid(self):self.assertEqual(layout(self.layout,800,400)[-1]['box'],[600,200,800,400])
    def test_staggered(self):self.assertEqual(len(layout('3;125;0;875;500\n4;0;500;1000;1000',800,400)),7)
    def test_short_layout(self):
        r=layout("3,4",800,400);self.assertEqual(len(r),7);self.assertEqual(r[0]["box"],[100,0,300,200]);self.assertEqual(r[-1]["box"],[600,200,800,400])
    def test_overlap(self):
        with self.assertRaises(ValueError):layout('4;0;0;1000;600\n4;0;500;1000;1000',800,400)
    def test_small(self):
        with self.assertRaises(ValueError):layout('20;0;0;1000;1000',800,400)
    def test_invalid_images(self):
        with self.assertRaises(ValueError):split(b'not image',self.layout)
    def test_roundtrip(self):
        m,parts=read(self.packet);self.assertEqual(len(parts),8);self.assertFalse(m['physical_count_confirmed']);self.assertEqual(len({r['sha256'] for r,b in parts}),8)
    def rewrite(self,name,value):
        f=io.BytesIO()
        with ZipFile(io.BytesIO(self.packet)) as a,ZipFile(f,'w') as b:
            for n in a.namelist():b.writestr(n,value if n==name else a.read(n))
        return f.getvalue()
    def test_tampered_crop(self):
        with self.assertRaises(ValueError):read(self.rewrite('R01C01.png',b'fake'))
    def test_tampered_manifest(self):
        with ZipFile(io.BytesIO(self.packet)) as z:m=json.loads(z.read('manifest.json'))
        m['physical_count_confirmed']=True
        with self.assertRaises(ValueError):read(self.rewrite('manifest.json',json.dumps(m)))
    def test_bad_zip(self):
        with self.assertRaises(ValueError):read(b'not zip')
    def test_ocr_preserves_unknown(self):
        r=review(self.packet,self.fake);self.assertEqual(r['recognized'],4);self.assertEqual(len(r['rows']),8);self.assertFalse(r['verified']);self.assertTrue(all(not x['confirmed'] for x in r['rows']))
    def test_ocr_missing(self):
        with self.assertRaises(ValueError):review(self.packet,lambda u:self.fake(u)[:-1])
    def test_ocr_mismatched_hash(self):
        def wrong(u):
            r=self.fake(u);r[0]['observation']['sha256']='x';return r
        with self.assertRaises(ValueError):review(self.packet,wrong)
    def test_sheet(self):
        rows=sheet(review(self.packet,self.fake));self.assertEqual(len(rows),8);self.assertTrue(rows[0]['query']);self.assertFalse(rows[1]['query']);self.assertIn('GRX22',rows[0]['candidate_codes']);self.assertIn('Brak nazwy',csv_bytes(rows).decode('utf-8-sig'))
    def test_ui_zip(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t);d=Data(p/'db',p/'photos');ui=UI(d,'x')
            try:
                self.assertIn('Zdjęcie całej kolekcji',ui.page('/workbench').decode());path,_,data=ui.action('work-group-split',{'layout':[self.layout]},[self.blob]);self.assertEqual(path,'download-zip');self.assertEqual(len(read(data)[1]),8);self.assertFalse(d.catalog.all())
                with self.assertRaises(ValueError):ui.action('work-group-review',{},[data])
            finally:d.close()
class PurchaseTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();p=Path(self.tmp.name);self.d=Data(p/'db',p/'photos');c=Car('HW1','Toyota szara','Toyota Land Cruiser 80','Hot Wheels','HW Hot Trucks','2021','GRX22','7/10','grey','sealed','new',(),'test','confirmed');self.d.catalog.add_many([c,replace(c,sku='HW2'),replace(c,sku='HW3',color='white')]);self.report=export_report(reviewed(real_scope(),'GRX22',c,['2','10'],True));self.costs=Costs('5','1','0','10','0','.30','0','0')
    def tearDown(self):self.d.close();self.tmp.cleanup()
    def calc(self,sell='100',discount='0',confirmed=True):return plan(self.d.catalog,['HW1','HW2','HW3'],[self.report],DAY,confirmed,self.costs,90,sell,discount)
    def test_purchase_coverage(self):
        r=self.calc();self.assertEqual(r['assumed_sold'],2);self.assertEqual(r['unpriced'],1);self.assertEqual(str(r['forecast']['gross_eur']),'9.06');self.assertEqual(str(r['forecast']['profit_before_tax_eur']),'1.54');self.assertFalse(r['complete_value'])
    def test_purchase_discount(self):
        r=self.calc('50','20');self.assertEqual(r['assumed_sold'],1);self.assertEqual(str(r['forecast']['gross_eur']),'3.62')
    def test_purchase_invalid(self):
        for a,b in [('101','0'),('0','101'),('-1','0')]:
            with self.assertRaises(ValueError):self.calc(a,b)
    def test_purchase_not_approved(self):
        with self.assertRaises(ValueError):self.calc(confirmed=False)
    def test_purchase_ui(self):
        ui=UI(self.d,'x');self.assertIn('opłacalność zakupu z raportów',ui.page('/market-research').decode());f={k:[v] for k,v in dict(skus='HW1\nHW2\nHW3',as_of=DAY,confirmed='yes',purchase='5',inbound='1',other='0',fee_percent='10',fee_fixed_per_order='0',packing_per_order='.30',outbound_per_order='0',target_profit='0',days='90',sell_percent='100',discount_percent='0').items()};p,m,h=ui.action('product-research-purchase',f,[self.report]);self.assertIn('1.54',h);self.assertIn('Brak pełnej wyceny',h);self.assertFalse(self.d.comps.all())
