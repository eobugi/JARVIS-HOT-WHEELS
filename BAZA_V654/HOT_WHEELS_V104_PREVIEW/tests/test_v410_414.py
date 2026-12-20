import copy,json,subprocess,sys,tempfile,unittest,zipfile
from pathlib import Path
from unittest.mock import patch
from PIL import Image,ImageDraw
from jarvis_hw import apple_auto_v414 as m, apple_panel_v404 as panel
ROOT=Path(__file__).resolve().parents[2]

def native_box(row,b,size):
    x,y,r,d=row['box'];iw,ih=row['size'];w,h=size
    return [((b[0]*w-x)/(r-x)*(iw-24)+12)/iw,((b[1]*h-y)/(d-y)*(ih-24)+12)/ih,((b[2]*w-x)/(r-x)*(iw-24)+12)/iw,((b[3]*h-y)/(d-y)*(ih-24)+12)/ih]

class Base(unittest.TestCase):
 @classmethod
 def setUpClass(cls):cls.p=m.freeze(ROOT);cls.h=m.sha(cls.p)
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.base=Path(self.tmp.name)
  self.photo=self.base/'new.png';im=Image.new('RGB',(480,320),'white');dr=ImageDraw.Draw(im);dr.rectangle((30,30,190,170),fill='black');dr.ellipse((250,80,440,280),fill='black');im.save(self.photo)
  self.b=[.30,.30,.55,.38];self.b2=[.30,.55,.55,.63]
  self.ref=dict(schema='jarvis-label-reference-v48',source_sha256=m.digest(self.photo.read_bytes()),width=480,height=320,kind='independent_unverified',region_kind='label_reference',reviewer_note='Synthetic fixture, not an independent collection',complete_review=True,regions=[dict(id='R0001',box=self.b,expected="'70 Ford Escort RS1600"),dict(id='R0002',box=self.b2,expected='Batmobile')])
  self.out=self.base/'input';self.man=m.prepare(ROOT,self.p,self.h,self.photo,self.out);self.mh=m.sha(self.man)
  self.raw=[dict(file=r['id']+'.png',lines=[]) for r in self.man['reads']]
  self.add('full',self.b,'70 FORD ESCORT RS1600');self.add('tile01',self.b,'70 FORD ESCORT RS1600');self.add('full',self.b2,'BATMOBILE')
 def add(self,id,b,text,confidence=1):
  row=next(r for r in self.man['reads'] if r['id']==id);raw=next(r for r in self.raw if r['file']==id+'.png');raw['lines'].append(dict(text=text,confidence=confidence,box=native_box(row,b,self.man['size'])))
 def args(self):return (ROOT,self.p,self.h,self.out,self.man,self.mh)
 def pred(self):return m.predict(*self.args(),self.raw)
 def score(self,pred=None,ref=None,rh=None):
  p=self.pred() if pred is None else pred;r=self.ref if ref is None else ref
  return m.evaluate(*self.args(),self.raw,p,m.sha(p),self.photo,r,m.sha(r) if rh is None else rh)

class V410(Base):
 def test_blind(self):self.assertEqual(len(self.man['reads']),5);self.assertNotIn('Ford',json.dumps(self.man));self.assertFalse(self.man['manual_geometry']);self.assertIn(m.SWIFT,self.p['freeze']['files'])
 def test_known(self):
  with zipfile.ZipFile(ROOT/panel.PHOTOS) as z:self.photo.write_bytes(z.read(next(n for n in z.namelist() if n.startswith('originals/'))))
  self.assertRaisesRegex(ValueError,'Known development',m.prepare,ROOT,self.p,self.h,self.photo,self.base/'bad')
 def test_no_overwrite(self):self.assertRaises(FileExistsError,m.prepare,ROOT,self.p,self.h,self.photo,self.out)
 def test_tamper(self):
  (self.out/'full.png').write_bytes(b'changed');self.assertRaisesRegex(ValueError,'Image hash',m.verify_input,*self.args())
 def test_unbound_runner(self):
  p=copy.deepcopy(self.p);p['freeze']['files'].pop(m.SWIFT);p['freeze_sha256']=m.sha(p['freeze']);self.assertRaisesRegex(ValueError,'runner',m.verify_protocol,ROOT,p,m.sha(p))
 def test_native_mock(self):
  with patch.object(m.platform,'system',return_value='Darwin'),patch.object(m.platform,'machine',return_value='arm64'),patch.object(m.subprocess,'run',return_value=subprocess.CompletedProcess([],0,json.dumps(self.raw).encode(),b'')) as mock:
   self.assertEqual(m.native_read(*self.args()),self.raw);self.assertEqual(len(mock.call_args.args[0]),7);self.assertTrue(mock.call_args.args[0][1].endswith('vision_boxes.swift'))
 def test_native_guard(self):
  with patch.object(m.platform,'system',return_value='Linux'):self.assertRaises(RuntimeError,m.native_read,*self.args())

class V411(Base):
 def test_project(self):
  obs,_=m.import_batch(*self.args(),self.raw)
  for o in (obs[0],obs[2]):
   for a,b in zip(o['box'],self.b):self.assertAlmostEqual(a,b,places=10)
 def test_padding(self):
  self.raw[0]['lines'].append(dict(text='PAD',confidence=1,box=[0,0,.005,.005]));obs,excluded=m.import_batch(*self.args(),self.raw);self.assertEqual(len(excluded),1);self.assertEqual(excluded[0]['geometry'],'padding_only')
 def test_invalid_box(self):
  self.raw[0]['lines'][0]['box']=[0,0,2,1];self.assertRaisesRegex(ValueError,'coordinates',self.pred)
 def test_missing(self):self.raw.pop();self.assertRaises(ValueError,self.pred)
 def test_duplicate(self):self.raw[-1]=self.raw[0];self.assertRaises(ValueError,self.pred)
 def test_nonfinite(self):self.raw[0]['lines'][0]['confidence']=float('nan');self.assertRaises(ValueError,self.pred)
 def test_error(self):self.raw[0]['error']='failed';self.assertRaises(ValueError,self.pred)

class V412(Base):
 def test_merge(self):
  p=self.pred();self.assertEqual(len(p['rows']),2);self.assertEqual(len(p['rows'][0]['observations']),2)
 def test_same_name_different_place(self):
  self.raw[0]['lines'][1]['text']='70 FORD ESCORT RS1600';self.assertEqual(len(self.pred()['rows']),2)
 def test_same_tile(self):
  self.add('full',self.b,'70 FORD ESCORT RS1600');self.assertEqual(len(self.pred()['rows']),3)
 def test_conflict(self):
  self.raw[1]['lines'][0]['text']='BATMOBILE';r=self.pred()['rows'][0];self.assertGreaterEqual(len(r['candidates']),2);self.assertIsNone(r['preferred_review_name'])
 def test_no_chain(self):
  def o(i,x):return dict(id=str(i),tile=str(i),box=[x,.1,x+.2,.2],confidence=1)
  self.assertEqual(len(m.clusters([o(1,.1),o(2,.15),o(3,.20)])),2)

class V413(Base):
 def test_suggestion(self):
  p=self.pred();self.assertTrue(p['rows'][0]['catalog_supported']);self.assertTrue(any('Escort' in c['name'] for c in p['rows'][0]['candidates']));self.assertTrue(all(not r['confirmed'] and r['preferred_review_name'] is None for r in p['rows']));self.assertFalse(p['pricing_approved'])
 def test_irrelevant(self):
  self.add('full',[.1,.1,.2,.2],'3+');p=self.pred();self.assertEqual(sum(r['catalog_supported'] for r in p['rows']),2);self.assertEqual(len(p['rows']),3)
 def test_low_confidence(self):
  self.raw[0]['lines'][1]['confidence']=.2;self.assertEqual(sum(r['catalog_supported'] for r in self.pred()['rows']),1)
 def test_order(self):
  p=self.pred();self.raw.reverse();q=self.pred();self.assertEqual(p['rows'],q['rows'])

class V414(Base):
 def test_score(self):
  s=self.score()['metrics'];self.assertEqual(s['spatial_matches'],2);self.assertEqual(s['candidate_found'],2);self.assertEqual(s['false_positive_proposals'],0)
 def test_missed_wrong(self):
  self.raw[0]['lines'][1]['text']='nonsense';self.raw[0]['lines'][0]['text']='BATMOBILE';self.raw[1]['lines'][0]['text']='BATMOBILE';s=self.score()['metrics'];self.assertEqual(s['spatial_matches'],1);self.assertEqual(s['missed_labels'],1);self.assertEqual(s['candidate_found'],0)
 def test_false_positive(self):
  self.add('full',[.1,.1,.2,.2],'BATMOBILE');s=self.score()['metrics'];self.assertEqual(s['false_positive_proposals'],1);self.assertEqual(s['spatial_matches'],2)
 def test_reference_hash(self):self.assertRaisesRegex(ValueError,'Reference hash',self.score,None,None,'0'*64)
 def test_prediction_replay(self):
  p=self.pred();p['rows'][0]['confirmed']=True;self.assertRaisesRegex(ValueError,'Prediction replay',self.score,p)
 def test_unknown(self):
  r=copy.deepcopy(self.ref);r['regions'][0]['expected']=None;s=self.score(ref=r)['metrics'];self.assertEqual(s['known_labels'],1);self.assertEqual(s['spatial_matches'],2)
 def test_one_to_one(self):
  rows=[dict(box=[.1,.1,.4,.4]),dict(box=[.12,.12,.41,.41])];refs=[dict(box=[.1,.1,.4,.4])];self.assertEqual(len(m.pair(rows,refs)),1)
 def test_cli(self):
  p=self.base/'p.json';raw=self.base/'raw.json';pred=self.base/'pred.json';m.write_new(p,self.p);m.write_new(raw,self.raw)
  cmd=[sys.executable,'-B','-m','jarvis_hw.apple_auto_v414','predict',str(ROOT),str(p),self.h,str(self.out),self.mh,str(raw),'--out',str(pred)]
  r=subprocess.run(cmd,capture_output=True);self.assertEqual(r.returncode,0,r.stderr);self.assertEqual(r.stdout.decode().strip(),m.sha(m.load(pred)));self.assertNotEqual(subprocess.run(cmd,capture_output=True).returncode,0)
