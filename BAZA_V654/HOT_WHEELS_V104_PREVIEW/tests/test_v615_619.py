import unittest
from unittest.mock import patch
from PIL import Image
from jarvis_hw.detail_v615 import inspect, summarize
from jarvis_hw.scene_v619 import scan
from test_v505_509 import img

class Detail(unittest.TestCase):
    def setUp(self):
        self.im=Image.new('RGB',(100,50))
        self.row=dict(box=(0,0,100,50),candidates=[dict(sha256='a',reviewed=True),dict(sha256='b',reviewed=True)],confirmed=True)
        self.bank={'a':[1]*30,'b':[2]*30}
    def test_preference(self):
        with patch('jarvis_hw.detail_v615.signature',return_value=[2]*30):
            r=inspect(self.row,self.im,self.bank)
        self.assertEqual(r['detail_preference'],'second'); self.assertIn('detail_conflicts_with_rank',r['detail_issues'])
        self.assertEqual(r['candidates'],self.row['candidates']); self.assertFalse(r['confirmed']); self.assertTrue(self.row['confirmed'])
    def test_missing(self):
        with patch('jarvis_hw.detail_v615.signature',return_value=None):
            r=inspect(self.row,self.im,self.bank)
        self.assertIsNone(r['detail_preference']); self.assertIn('query_markings_unavailable',r['detail_issues'])
    def test_bad_box(self):
        r=inspect(dict(self.row,box=(-1,0,100,50)),self.im,self.bank)
        self.assertIn('invalid_detail_crop',r['detail_issues'])
    def test_tie(self):
        with patch('jarvis_hw.detail_v615.signature',return_value=[1]*30):
            r=inspect(self.row,self.im,{'a':[1]*30,'b':[1]*30})
        self.assertIn('detail_not_discriminative',r['detail_issues'])
    def test_unreviewed(self):
        with patch('jarvis_hw.detail_v615.signature',return_value=[1]*30):
            r=inspect(dict(self.row,candidates=[dict(sha256='a',reviewed=False),self.row['candidates'][1]]),self.im,self.bank)
        self.assertIsNone(r['detail_preference'])
    def test_summary(self):
        self.assertEqual(summarize([{'detail_issues':['x']},{'detail_issues':['x']}])['issue_counts'],{'x':2})
    def test_scan(self):
        r=scan(img(),[]); self.assertFalse(r['valuation_allowed']); self.assertIn('detail_diagnostics',r)
    def test_invalid_margin(self):
        with self.assertRaises(ValueError): inspect(self.row,self.im,self.bank,True)
