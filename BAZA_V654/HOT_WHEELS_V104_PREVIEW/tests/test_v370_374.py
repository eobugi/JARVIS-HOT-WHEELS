import copy,json,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace
from jarvis_hw import recognition_v374 as m, market_data_v364 as vault
from test_v61 import lot,row,csv_rows
ROOT=Path(__file__).resolve().parents[1]
CAT=ROOT.parent/'KATALOGI/JARVIS_HOT_WHEELS_KATALOG_1_64_V26.zip'
REFS=ROOT.parent/'JARVIS_HOT_WHEELS_RESEARCH_V24_PREVIEW/examples/real_photos/variant_references.json'

def idx(*names):
    return m.ReviewIndex(SimpleNamespace(names={str(i):dict(eligible=[dict(name=n)],excluded=[]) for i,n in enumerate(names)}))
def reads(texts):
    return [dict(id=str(i),source_sha256='a'*64,box=[0,0,20,20],profile=str(i),lines=[dict(text=t,confidence=c,box=[.1,.1,.4,.2])]) for i,(t,c) in enumerate(texts)]
def base(*names,status='manual_review_only'):
    return dict(candidates=[dict(name=n) for n in names],status=status,excluded_scope=[])
class V370(unittest.TestCase):
    def test_tokens(self):self.assertEqual(m.signature("'94 Toyota Supra"),m.signature('1994 Toyota Supra'))
    def test_boundary(self):self.assertEqual(idx('BMW M4 GT3').exact('BMW M4 GT30'),[])
    def test_century(self):self.assertEqual(idx('1994 Toyota Supra').exact('2094 Toyota Supra'),[])
    def test_maximal(self):self.assertEqual([x['name'] for x in idx('Toyota Supra',"'94 Toyota Supra").exact('noise 1994 Toyota Supra')],["'94 Toyota Supra"])
class V371(unittest.TestCase):
    def test_repeated(self):
        x=m.review(idx("'98 Honda Prelude"),reads([('x 98 Honda Prelude',.4),('98 Honda Prelude',.35)]),base());self.assertEqual(x['preferred_review_name'],"'98 Honda Prelude");self.assertFalse(x['confirmed']);self.assertFalse(x['independent_reads'])
    def test_single(self):self.assertIsNone(m.review(idx('Honda Prelude'),reads([('Honda Prelude',.8)]),base())['preferred_review_name'])
    def test_scope(self):self.assertIsNone(m.review(idx('Honda Prelude'),reads([('Honda Prelude',.8)]),base('Honda Prelude',status='scope_review'))['preferred_review_name'])
    def test_mixed(self):
        r=reads([('Honda Prelude',.8),('Honda Prelude',.8)]);r[1]['box']=[0,1,20,20];self.assertRaises(ValueError,m.review,idx('Honda Prelude'),r,base())
    def test_conflict(self):self.assertIsNone(m.review(idx('Honda Prelude','Honda Civic'),reads([('Honda Prelude',.5),('Honda Prelude',.5)]),base('Honda Civic'))['preferred_review_name'])
class V372(unittest.TestCase):
    def test_missing_year(self):
        x=m.review(idx('Toyota Supra',"'94 Toyota Supra"),reads([('Toyota Sopra',.92)]),base('Toyota Supra'));self.assertIsNone(x['preferred_review_name']);self.assertIn('model_year_unresolved',x['blocks'])
    def test_explicit_year(self):
        x=m.review(idx('Toyota Supra',"'94 Toyota Supra"),reads([('94 Toyota Supra',.8),('94 Toyota Supra',.8)]),base("'94 Toyota Supra"));self.assertEqual(x['preferred_review_name'],"'94 Toyota Supra")
    def test_multiple_names(self):
        x=m.review(idx('Toyota Supra','Honda Civic'),reads([('Toyota Supra Honda Civic',.8),('Toyota Supra Honda Civic',.8)]),base());self.assertIsNone(x['preferred_review_name'])
class V373(unittest.TestCase):
    def test_code_clue(self):
        r=json.loads(REFS.read_text())[0]; x=m.review(idx(r['casting']),reads([(r['casting']+' '+r['code'],.9)]),base(r['casting'])); o=m.variant_options(x,[r]);self.assertTrue(o[0]['code_clue']);self.assertFalse(o[0]['variant_confirmed'])
    def test_other_code(self):
        r=json.loads(REFS.read_text())[0];r2=dict(r,code='ABC12');x=m.review(idx(r['casting']),reads([(r['casting']+' ABC12',.9)]),base(r['casting']));o=m.variant_options(x,[r,r2]);self.assertEqual(o[0]['reference']['code'],'ABC12');self.assertIn('different_code',o[1]['conflicts'])
    def test_review_price(self):
        l=lot();r=m.review(idx('Toyota Supra'),reads([('Toyota Supra',.8)]),base('Toyota Supra'));sku=l['rows'][0]['id']
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'sales.db';vault.initialize(p,mode='simulation');vault.ingest(p,l,csv_rows([row(i) for i in (1,2,3)]),'2026-12-10',mode='simulation',reviewed=True)
            self.assertRaises(ValueError,m.reviewed_prices,r,l,sku,p,'2026-12-10',mode='simulation')
            x=m.reviewed_prices(r,l,sku,p,'2026-12-10',mode='simulation',reviewed=True);self.assertEqual(x['price']['samples'],3);self.assertFalse(x['pricing_approved'])
            r['source_sha256']='b'*64;self.assertRaises(ValueError,m.reviewed_prices,r,l,sku,p,'2026-12-10',mode='simulation',reviewed=True)
class V374(unittest.TestCase):
    def test_real_replay(self):
        r=m.replay(json.loads((ROOT/'checkpoints/v310_314/real/report.json').read_text()),CAT,json.loads(REFS.read_text()));self.assertEqual(r['metrics'],dict(crops=11,baseline_top1=3,top1=3,wrong_top1=0,abstained=8));self.assertFalse(r['independent_holdout']);self.assertFalse(r['new_ocr_run'])
    def test_hash(self):self.assertRaises(ValueError,m.replay,dict(schema='jarvis-collection-ocr-v314',catalog_sha256='bad'),CAT,[])
if __name__=='__main__':unittest.main()
