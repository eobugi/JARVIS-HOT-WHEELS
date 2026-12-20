import unittest
from test_v440_444 import car,ref
from jarvis_hw.windows_v460 import pyramid,contrast
from jarvis_hw.locate_v461 import surface
from jarvis_hw.merge_v462 import merge,overlap
from jarvis_hw.collection_v463 import scan
from jarvis_hw.audit_v464 import audit
from PIL import Image
class Dense(unittest.TestCase):
    def setUp(self):
        self.b=(0,0,20,10)
        self.r=dict(box=self.b,variant='test',error=1,scale=80)
    def test_scales(self):self.assertEqual(len(list(pyramid(Image.new('RGB',(800,600))))),6)
    def test_guard(self):self.assertRaises(ValueError,list,pyramid(Image.new('RGB',(10,100))))
    def test_flat(self):self.assertEqual(contrast(car('white')).getextrema(),(128,128))
    def test_surface(self):
        im=car().resize((24,10))
        self.assertEqual(surface(im,contrast(im),im).size,(1,1))
    def test_iou(self):self.assertEqual(overlap(self.b,(10,0,30,10)),1/3)
    def test_merge(self):self.assertEqual(len(merge([self.r,self.r])),1)
    def test_repeated(self):self.assertEqual(len(merge([self.r,dict(self.r,box=(40,0,60,10))])),2)
    def test_empty(self):self.assertEqual(merge([]),[])
    def test_same_photo(self):
        a=ref('test',car())
        self.assertFalse(scan(a['image'],[dict(a,parent_sha256=a['sha256'])])['rows'])
    def test_unique(self):
        result=audit(dict(rows=[dict(box=self.b,candidates=[self.r])]),[self.r,self.r])
        self.assertEqual((result['located'],result['top1']),(1,1))
    def test_threshold(self):self.assertRaises(ValueError,audit,dict(rows=[]),[],0)
    def test_missing(self):self.assertEqual(audit(dict(rows=[]),[self.r])['top3'],0)
