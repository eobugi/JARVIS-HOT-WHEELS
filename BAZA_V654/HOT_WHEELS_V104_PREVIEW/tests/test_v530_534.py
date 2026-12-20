import unittest
from PIL import Image
from jarvis_hw.query_v530 import scope,prepare,diagnostics
from jarvis_hw.rank_v474 import search
from jarvis_hw.scene_v534 import scan
from test_v505_509 import img

class QueryTests(unittest.TestCase):
    def setUp(self): self.im=Image.new('RGB',(32,12),'blue')
    def test_exact(self):
        with scope() as s:
            self.assertEqual(prepare(self.im,lambda x:1),1)
            self.assertEqual(prepare(self.im.copy(),lambda x:2),1)
            self.assertEqual((s['builds'],s['hits']),(1,1))
    def test_pixels(self):
        with scope() as s:
            prepare(self.im,lambda x:1); self.im.putpixel((0,0),(0,0,0)); self.assertEqual(prepare(self.im,lambda x:2),2)
    def test_size(self):
        with scope() as s:
            prepare(self.im,lambda x:1); self.assertEqual(prepare(self.im.resize((12,32)),lambda x:2),2)
    def test_mode(self):
        with scope() as s:
            prepare(self.im,lambda x:1); self.assertEqual(prepare(self.im.convert('L'),lambda x:2),2)
    def test_copy(self):
        with scope():
            v=prepare(self.im,lambda x:[1]); v.append(2); v=prepare(self.im,lambda x:[]); self.assertEqual(v,[1]); v.append(3); self.assertEqual(prepare(self.im,lambda x:[]),[1])
    def test_limit(self):
        with scope(1) as s:
            prepare(self.im,lambda x:1); prepare(self.im.convert('L'),lambda x:2); self.assertEqual(prepare(self.im,lambda x:3),3); self.assertEqual(s['evictions'],2)
    def test_bypass(self):
        with scope() as s:
            prepare(self.im.convert('RGBA'),lambda x:1); prepare(Image.new('L',(1001,1000)),lambda x:2); self.assertEqual(s['bypasses'],2)
    def test_cleanup(self):
        with self.assertRaises(RuntimeError):
            with scope() as s:
                prepare(self.im,lambda x:1); raise RuntimeError()
        self.assertFalse(s['cache']); self.assertEqual(prepare(self.im,lambda x:2),2)
    def test_search_equivalence(self):
        expected=[search(self.im,[], 'parent', flag) for flag in (False,True)]
        with scope() as s:
            self.assertEqual([search(self.im,[],'parent',flag) for flag in (False,True)],expected)
            self.assertEqual((s['builds'],s['hits']),(1,1))
    def test_integration(self):
        result=scan(img(),[]); self.assertIn('query_diagnostics',result); self.assertFalse(result['confirmed']); self.assertFalse(result['valuation_allowed'])
    def test_diagnostics(self):
        with scope() as s:
            prepare(self.im,lambda x:1); prepare(self.im,lambda x:2); self.assertEqual(diagnostics(s)['requests'],2)
