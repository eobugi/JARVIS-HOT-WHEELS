import unittest, tempfile, pathlib
from jarvis_hw.rank import Catalog
from jarvis_hw.distorted_v105 import Distorted
from jarvis_hw.evidence import FLAGS
class DistortedTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);p=pathlib.Path(self.tmp.name)/'cat.csv';p.write_text('name,source,status,reason\nAlpha Thunder,local,eligible,\nAlpha Thunder 55,local,eligible,\nZebra Falcon,local,excluded,\n');self.d=Distorted(Catalog(p))
    def test_distorted(self):self.assertTrue(self.d.find('ALPHA THUNBER'))
    def test_generic_and_short(self):
        for s in ['Hot Wheels','Alpha','194/250','xyz abc','Alpha 123']:self.assertFalse(self.d.find(s))
    def test_numeric(self):self.assertFalse(self.d.find('Alpha Thunder 56'))
    def test_excluded(self):self.assertEqual(self.d.find('ZEBRA FALCON')[0][0],'zebrafalcon')
    def test_preserve_and_no_confirm(self):
        r=dict(schema='jarvis-candidate-audit-v1',**FLAGS,rows=[dict(id='L1',status='no_candidate',confirmed=False,candidates=[],excluded_scope=[],observations=[dict(id='O1',tile='t',text='Alpha Thunber',confidence=.9,box=[0,0,.2,.1])],**FLAGS)])
        a=self.d.apply(r);self.assertEqual(a['rows'][0]['candidates'][0]['name'],'Alpha Thunder');self.assertFalse(a['rows'][0]['confirmed']);self.assertFalse(r['rows'][0]['candidates']);self.assertEqual(self.d.apply(a)['rows'],a['rows'])
    def test_low_confidence(self):
        r=dict(schema='jarvis-candidate-audit-v1',**FLAGS,rows=[dict(id='L1',status='no_candidate',confirmed=False,candidates=[],excluded_scope=[],observations=[dict(id='O1',tile='t',text='Alpha Thunder',confidence=.2,box=[0,0,.2,.1])])]);self.assertFalse(self.d.apply(r)['distorted_audit'])
