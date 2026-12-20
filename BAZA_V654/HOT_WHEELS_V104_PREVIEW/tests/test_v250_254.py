import copy,json,tempfile,unittest,zipfile,shutil
from pathlib import Path
from jarvis_hw import ebay_browse_v128 as e
from jarvis_hw.browse_envelope_v250 import validate_page
from jarvis_hw.browse_transport_v251 import decode_response
from jarvis_hw.valuation_support_v252 import summarize
from jarvis_hw.fixture_auction_v230 import create_snapshot
from jarvis_hw.fixture_valuation_v231 import bundles
from jarvis_hw.catalog_source_audit_v253 import audit,V25,V26
from jarvis_hw.evidence_readiness_v254 import inspect,main
ROOT=Path(__file__).resolve().parents[2]
ENV={'JARVIS_EBAY_ACCESS_TOKEN':'fake-local-token'}
class V250(unittest.TestCase):
    def test_missing(self):self.assertRaises(ValueError,e.parse,{})
    def test_zero(self):self.assertEqual(e.parse({'total':0})['rows'],[])
    def test_bad_totals(self):
        for total in (False,-1,'0',None,0.0):
            with self.subTest(total=total):self.assertRaises(ValueError,validate_page,{'total':total,'itemSummaries':[]})
    def test_contradiction(self):self.assertRaises(ValueError,validate_page,{'total':0,'itemSummaries':[{}]})
    def test_next_contradiction(self):self.assertRaises(ValueError,validate_page,{'total':0,'next':'page2'})
    def test_bad_next(self):
        for n in (False,{},None,' '):self.assertRaises(ValueError,validate_page,{'itemSummaries':[],'next':n})
    def test_partial(self):self.assertTrue(e.parse({'total':30,'itemSummaries':[],'next':'page2'})['has_next'])
    def test_total_smaller(self):self.assertRaises(ValueError,validate_page,{'total':1,'itemSummaries':[{},{}]})
class V251(unittest.TestCase):
    def probe(self,raw,status=200):return e.probe('Hot Wheels',authorized=True,env=ENV,request=lambda req:(status,raw,{}))
    def test_duplicate(self):self.assertEqual(self.probe(b'{"total":0,"total":0}')['state'],'invalid_response')
    def test_nested_duplicate(self):self.assertRaises(ValueError,decode_response,b'{"itemSummaries":[{"x":1,"x":2}]}')
    def test_nonfinite(self):self.assertEqual(self.probe(b'{"total":0,"x":NaN}')['state'],'invalid_response')
    def test_types(self):
        for raw in (None,'{}',[],b'',b'[]',b' '*65537):self.assertEqual(self.probe(raw)['state'],'invalid_response')
    def test_http_status(self):
        for status in (True,'200',None,999):self.assertEqual(self.probe(b'{"total":0}',status)['state'],'invalid_response')
    def test_valid(self):self.assertEqual(self.probe(b'{"total":0}')['state'],'received')
    def test_no_provider_text(self):self.assertEqual(self.probe(b'private token',403),{'state':'unavailable','http_status':403})
class V252(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as d:cls.a,cls.b,cls.c=bundles(create_snapshot(Path(d)))
    def test_no_sales(self):
        r=summarize(self.a);self.assertEqual((r['priced_units'],r['unique_priced_sale_observations'],r['unpriced_units']),(0,0,25))
    def test_reuse(self):
        r=summarize(self.b);self.assertEqual((r['priced_units'],r['priced_identities'],r['unique_priced_sale_observations'],r['reused_evidence_units']),(2,1,3,1))
    def test_fixture(self):
        r=summarize(self.b);self.assertTrue(r['fixture_only']);self.assertFalse(any(r[k] for k in ('source_authenticated','live_price_known','purchase_approved','automatic_bid','notification_sent')))
    def test_changed(self):
        b=copy.deepcopy(self.b);b['result']['coverage']['priced']=25;self.assertRaises(ValueError,summarize,b)
class V253(unittest.TestCase):
    def test_actual(self):
        r=audit(ROOT/'KATALOGI');self.assertEqual((r['source_index_rows'],r['v25_import_rows'],r['v26_import_rows'],r['v26_unique_names']),(6645,6358,3518,3241));self.assertFalse(r['variant_prices_present'])
    def changed(self,filename,member,transform):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);other=V25 if filename==V26 else V26;shutil.copyfile(ROOT/'KATALOGI'/other,p/other)
            with zipfile.ZipFile(ROOT/'KATALOGI'/filename) as old,zipfile.ZipFile(p/filename,'w',zipfile.ZIP_DEFLATED) as z:
                for n in old.namelist():
                    raw=old.read(n);z.writestr(n,transform(raw) if n==member else raw)
            self.assertRaises(ValueError,audit,p)
    def test_modified_name(self):
        def f(b):
            a=json.loads(b);a[0]['name']='Changed';return json.dumps(a).encode()
        self.changed(V26,'classic_01.json',f)
    def test_modified_report(self):
        def f(b):
            a=json.loads(b);a['import_rows']+=1;return json.dumps(a).encode()
        self.changed(V25,'report.json',f)
    def test_lineage(self):
        def f(b):
            a=json.loads(b);a['source_sha256']='a'*64;return json.dumps(a).encode()
        self.changed(V26,'report.json',f)
class V254(unittest.TestCase):
    def test_actual(self):
        r=inspect(ROOT);self.assertEqual(r['sales_template_data_rows'],0);self.assertFalse(r['prices_available_from_inspected_files']);self.assertFalse(r['ebay_live_verified'])
    def test_nonempty(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);shutil.copytree(ROOT/'KATALOGI',p/'KATALOGI');(p/'SZABLON_SPRZEDAZY_V159.csv').write_bytes((ROOT/'SZABLON_SPRZEDAZY_V159.csv').read_bytes()+b'\nx;y;z\n');self.assertRaises(ValueError,inspect,p)
    def test_no_root(self):
        from contextlib import redirect_stdout
        import io
        with tempfile.TemporaryDirectory() as d,redirect_stdout(io.StringIO()) as out:self.assertEqual(main(['--root',d]),1);self.assertEqual(json.loads(out.getvalue()),{'state':'audit_failed'})
    def test_bad_zip(self):
        from contextlib import redirect_stdout
        import io
        with tempfile.TemporaryDirectory() as d,redirect_stdout(io.StringIO()) as out:
            p=Path(d);(p/'KATALOGI').mkdir();(p/'KATALOGI'/V25).write_bytes(b'bad archive');self.assertEqual(main(['--root',d]),1);self.assertEqual(json.loads(out.getvalue()),{'state':'audit_failed'})
