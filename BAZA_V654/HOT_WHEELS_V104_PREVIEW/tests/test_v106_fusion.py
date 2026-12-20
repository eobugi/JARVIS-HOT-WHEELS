import unittest,tempfile,pathlib
from jarvis_hw.fusion_v106 import Fusion
from jarvis_hw.rank import Catalog
from jarvis_hw.evidence import FLAGS
class FusionTest(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);p=pathlib.Path(t.name)/'cat.csv';p.write_text('name,source,status,reason\nAlpha Thunder,local,eligible,\nAlpha Thunder 55,local,eligible,\n');self.f=Fusion(Catalog(p))
    def row(self,texts,tiles=None):
        return dict(id='L1',box=[0,0,.4,.1],status='no_candidate',confirmed=False,candidates=[],excluded_scope=[],observations=[dict(id=str(i),text=t,confidence=.9,box=[0,0,.4,.1],tile=(tiles or [str(i) for i in range(len(texts))])[i]) for i,t in enumerate(texts)],**FLAGS)
    def apply(self,r):return self.f.apply(dict(schema='jarvis-candidate-audit-v1',rows=[r],**FLAGS))
    def test_complementary(self):
        a=self.apply(self.row(['Alpha Thxnder','Alxha Thunder']));self.assertEqual(a['rows'][0]['candidates'][0]['name'],'Alpha Thunder');self.assertEqual(a['fusion_audit'][0]['independent_sources'],1);self.assertFalse(a['automatic_promotion'])
    def test_duplicate(self):self.assertFalse(self.apply(self.row(['Alpha Thxnder']*5))['rows'][0]['candidates'])
    def test_same_tile(self):self.assertFalse(self.apply(self.row(['Alpha Thxnder','Alxha Thunder'],['t','t']))['rows'][0]['candidates'])
    def test_other_line(self):
        r=self.row(['Alpha Thxnder','Alxha Thunder']);r['observations'][1]['box']=[0,.5,.4,.6];self.assertFalse(self.apply(r)['rows'][0]['candidates'])
    def test_numeric(self):self.assertFalse(self.apply(self.row(['Alpha Thxnder 56','Alxha Thunder 56']))['rows'][0]['candidates'])
    def test_old_preserved(self):
        r=self.row(['Alpha Thxnder','Alxha Thunder']);r['status']='manual_review';r['candidates']=[dict(name='Alpha Thunder',score=.95)];self.assertEqual(self.apply(r)['rows'][0],r)
