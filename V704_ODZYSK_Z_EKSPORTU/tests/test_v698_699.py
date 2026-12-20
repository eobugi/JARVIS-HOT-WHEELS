import json,tempfile,unittest,zipfile
from pathlib import Path
from jarvis_hw.card_catalog_v698 import load_catalog,candidates,analyze

class CatalogTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.v25=Path(self.tmp.name)/'25.zip';self.v26=Path(self.tmp.name)/'26.zip'
        self.row=lambda n,s:{'name':n,'source':'https://hotwheels.fandom.com/wiki/'+s}
        with zipfile.ZipFile(self.v25,'w') as z:
            z.writestr('wiki_01.json',json.dumps([self.row('Example Car 100','Example'),self.row('Example Car 100','Other')]))
            z.writestr('wiki_02.json',json.dumps([self.row('Other Vehicle 200','Vehicle')]))
        with zipfile.ZipFile(self.v26,'w') as z:
            z.writestr('classic_01.json',json.dumps([self.row('Example Car 100','Example')]))
        self.index=load_catalog(self.v25,self.v26)
    def test_merge_preserves_collision_and_source(self):
        r=self.index['example car 100'];self.assertEqual(len(r),2);self.assertEqual(r[0]['catalogs'],['V25','V26'])
    def test_exact_with_surrounding_noise(self):
        r=candidates('Example CAR 100 %% a',self.index);self.assertEqual(r[0]['normalized_name'],'example car 100');self.assertTrue(r[0]['exact_text'])
    def test_fuzzy_is_not_exact(self):
        r=candidates('Examp1e Car 100',self.index);self.assertEqual(r[0]['normalized_name'],'example car 100');self.assertFalse(r[0]['exact_text'])
    def test_empty_and_noise(self):
        for q in ['', 'a', 'zzzzzzz']:
            self.assertEqual(candidates(q,self.index),[])
    def test_exact_never_confirms_or_values(self):
        r=analyze([{'ocr_text':'Example Car 100','confirmed':True,'valuation_allowed':True}],self.index)[0];self.assertFalse(r['confirmed']);self.assertFalse(r['valuation_allowed'])
    def test_v25_only_model_is_available(self):
        r=candidates('Other Vehicle 200',self.index);self.assertEqual(r[0]['sources'][0]['catalogs'],['V25'])
