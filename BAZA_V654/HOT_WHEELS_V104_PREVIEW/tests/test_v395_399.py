import copy,json,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace
from jarvis_hw import apple_review_v399 as m
ROOT=Path(__file__).resolve().parents[1]
IMAGES=ROOT/'checkpoints/v310_314/real'
CAT=ROOT.parent/'KATALOGI/JARVIS_HOT_WHEELS_KATALOG_1_64_V26.zip'
RAW=json.loads((ROOT.parent/'RAPORTY_M1/V394/apple_vision_44.json').read_text())
FROZEN=json.loads((IMAGES/'report.json').read_text())
def index(*names,excluded=()):
    return m.Index(SimpleNamespace(names={str(i):dict(eligible=[dict(name=n)] if n not in excluded else [],excluded=[dict(name=n)] if n in excluded else []) for i,n in enumerate(names)}))
def group(*texts):
    return {p:dict(lines=[dict(text=t,confidence=1)] if t else []) for p,t in zip(m.PROFILES,texts)}
class V395(unittest.TestCase):
    def test_import(self):
        x=m.import_reads(RAW,FROZEN,IMAGES);self.assertEqual(len(x),11);self.assertEqual(sum(map(len,x.values())),44)
    def test_missing(self):self.assertRaises(ValueError,m.import_reads,RAW[:-1],FROZEN,IMAGES)
    def test_duplicate(self):self.assertRaises(ValueError,m.import_reads,RAW[:-1]+RAW[:1],FROZEN,IMAGES)
    def test_invalid_confidence(self):
        r=copy.deepcopy(RAW);r[0]['lines'][0]['confidence']=True;self.assertRaises(ValueError,m.import_reads,r,FROZEN,IMAGES)
    def test_hash(self):
        f=copy.deepcopy(FROZEN);next(r for r in f['reads'] if r['id']=='crop01_gray')['image_sha256']='a'*64;self.assertRaises(ValueError,m.import_reads,RAW,f,IMAGES)
    def test_mixed(self):
        f=copy.deepcopy(FROZEN);next(r for r in f['reads'] if r['id']=='crop01_gray')['box']=[0,0,1,1];self.assertRaises(ValueError,m.import_reads,RAW,f,IMAGES)
class V396(unittest.TestCase):
    def test_threshold_only(self):self.assertIsNone(m.review(index('Honda Prelude'),group('','','','Honda Prelude'))['preferred_review_name'])
    def test_repeat(self):
        r=m.review(index('Honda Prelude'),group('Honda Prelude','Honda Prelude','',''));self.assertEqual(r['preferred_review_name'],'Honda Prelude');self.assertFalse(r['confirmed']);self.assertFalse(r['independent_reads'])
    def test_single_profile(self):
        g=group('Honda Prelude','','','Honda Prelude');g['gray']['lines']*=3;self.assertIsNone(m.review(index('Honda Prelude'),g)['preferred_review_name'])
    def test_trademark(self):self.assertEqual(index('Batmobile').match('BATMOBILE™')[0][1],'literal')
class V397(unittest.TestCase):
    def test_full_year(self):self.assertEqual(index('2024 Aston Martin Vantage GT3',"'24 Aston Martin Vantage GT3",excluded=("'24 Aston Martin Vantage GT3",)).match('2024 Aston Martin Vantage GT3')[0][0]['name'],'2024 Aston Martin Vantage GT3')
    def test_wrong_century(self):self.assertEqual(index('1993 Honda Civic').match('2093 Honda Civic'),[])
    def test_no_generic(self):self.assertEqual(index('Hot Wheels').match('Hot Wheels'),[])
    def test_one_edit(self):self.assertEqual(index('BMW M4 GT3').match('BMW MA GT3')[0][1],'one_edit')
    def test_suffix(self):self.assertEqual(index('1993 Honda Civic Coupe EX EJ1').match('1993 Honda Civic Coupe EX E')[0][1],'suffix_incomplete')
class V398(unittest.TestCase):
    def test_scope(self):self.assertIsNone(m.review(index('Batmobile',excluded=('Batmobile',)),group('Batmobile','Batmobile','',''))['preferred_review_name'])
    def test_disagree(self):self.assertIsNone(m.review(index('BMW M4 GT3','BMW M3 GT3'),group('BMW M4 GT3','BMW M4 GT3','BMW M3 GT3',''))['preferred_review_name'])
    def test_near_only(self):self.assertIsNone(m.review(index('BMW M4 GT3'),group('BMW MA GT3','BMW MA GT3','BMW MA GT3',''))['preferred_review_name'])
    def test_unique_with_near(self):self.assertEqual(m.review(index('Cadillac Celestiq'),group('Cadillac Celestio','Cadillac Celestio','Cadillac Celestiq',''))['preferred_review_name'],'Cadillac Celestiq')
    def test_numeric(self):self.assertIsNone(m.review(index('BMW M4 GT3'),group('BMW M5 GT3','BMW M5 GT3','BMW M4 GT3',''))['preferred_review_name'])
    def test_approx_rival(self):self.assertIsNone(m.review(index('Cadillac Celestiq','Cadillac Celestix'),group('Cadillac Celestio','Cadillac Celestio','Cadillac Celestiq',''))['preferred_review_name'])
class V399(unittest.TestCase):
    def test_real(self):
        r=m.replay(RAW,FROZEN,IMAGES,CAT);self.assertEqual(r['metrics'],dict(crops=11,top1=4,wrong_top1=0,abstained=7,candidate_found=11));self.assertFalse(r['independent_holdout']);self.assertFalse(r['remote_image_hash_verified']);self.assertFalse(r['pricing_approved'])
    def test_labels_only_for_score(self):
        f=copy.deepcopy(FROZEN);f['manual'][0]['reference']='Unknown Other';a=m.replay(RAW,FROZEN,IMAGES,CAT);b=m.replay(RAW,f,IMAGES,CAT);self.assertEqual([x['preferred_review_name'] for x in a['rows']],[x['preferred_review_name'] for x in b['rows']]);self.assertEqual(a['metrics']['top1']-1,b['metrics']['top1'])
    def test_bad_catalog(self):
        f=dict(FROZEN,catalog_sha256='a'*64);self.assertRaises(ValueError,m.replay,RAW,f,IMAGES,CAT)
if __name__=='__main__':unittest.main()
