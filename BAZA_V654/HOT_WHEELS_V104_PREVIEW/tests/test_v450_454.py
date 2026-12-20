import unittest,json
from test_v440_444 import car,ref
from jarvis_hw.review_v454 import export_bank,load_bank,render
from jarvis_hw.replay_v453 import evaluate
from jarvis_hw.retrieval_v452 import compile_bank,retrieve
from jarvis_hw.colour_v451 import describe,match
from PIL import ImageOps
class ReferenceTests(unittest.TestCase):
    def setUp(self):
        self.a=dict(ref('red',car()),parent_sha256='a')
        self.b=dict(ref('green',car('green')),parent_sha256='b')
    def test_roundtrip(self):
        a=load_bank(export_bank([self.a]))[0]
        self.assertFalse(a['reviewed'])
        self.assertEqual(a['image'],self.a['image'])
    def test_hash(self):self.assertRaises(ValueError,load_bank,export_bank([dict(self.a,sha256='wrong')]))
    def test_source(self):self.assertRaises(ValueError,load_bank,export_bank([dict(self.a,parent_sha256='')]))
    def test_colour(self):
        a=describe(car())
        self.assertGreater(match(a,a),match(a,describe(car('green'))))
    def test_mirror(self):
        self.assertGreater(match(describe(car()),describe(ImageOps.mirror(car()))),.95)
    def test_parent(self):self.assertEqual(retrieve(car('green'),compile_bank([self.a]),'a')['candidates'],[])
    def test_copy(self):self.assertEqual(retrieve(car(),compile_bank([self.a]),'b')['candidates'],[])
    def test_leak(self):self.assertRaises(ValueError,evaluate,[self.a],[self.a])
    def test_absence(self):
        result=evaluate([self.a],[self.b])
        self.assertEqual((result['paired'],result['absent']),(0,1))
        self.assertFalse(result['rows'][0]['valuation_allowed'])
    def test_html(self):
        q=dict(self.b,variant='<script>')
        page=render(evaluate([self.a],[q]),[self.a],[q])
        self.assertIn('&lt;script&gt;',page)
        self.assertNotIn('<script>',page)
