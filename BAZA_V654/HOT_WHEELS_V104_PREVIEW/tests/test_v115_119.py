import copy,json,tempfile,unittest
from pathlib import Path
from test_v110_114 import pair
from jarvis_hw import targeted_capture_v113 as c,targeted_import_v115 as i,tesseract_v116 as t,cross_engine_v117 as x,targeted_replay_v118 as r,auction_watch_v119 as a
from jarvis_hw.transfer import encoded
from jarvis_hw.workflow import digest

class V115(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name);self.blob,self.s,self.r=pair();self.folder=self.root/'crops';self.p=c.render(self.s,self.r,self.blob,self.folder)
        self.rows=[dict(file=f['file'],lines=[]) for f in self.p['files']]
    def tearDown(self):self.tmp.cleanup()
    def test_verify(self):self.assertEqual(i.verify(self.s,self.r,self.folder),self.p)
    def test_changed_png(self):
        (self.folder/self.p['files'][0]['file']).write_bytes(b'changed')
        with self.assertRaises(ValueError):i.verify(self.s,self.r,self.folder)
    def test_unmanifested(self):
        (self.folder/'extra').write_text('x')
        with self.assertRaises(ValueError):i.verify(self.s,self.r,self.folder)
    def test_missing_result(self):
        with self.assertRaises(ValueError):i.import_results(self.s,self.p,self.rows[1:],'fixture')
    def test_rotation(self):
        f=next(f for f in self.p['files'] if f['rotation_ccw']==90);z=next(q for q in self.rows if q['file']==f['file']);z['lines']=[dict(text='Blue Falcon',box=[.2,.6,.5,.9],confidence=.8)]
        box=i.import_results(self.s,self.p,self.rows,'fixture')['accepted'][0]['box'];reg=next(q for q in self.p['regions'] if q['id']==f['region']);
        for a,b in zip(box,c.source_box(reg['rect'],0,[.1,.2,.4,.5],320,240)):self.assertAlmostEqual(a,b)
    def test_quarantine(self):
        self.rows[0]['lines']=[dict(text='Noise',box=[-1,0,.4,.5],confidence=.8)];v=i.import_results(self.s,self.p,self.rows,'fixture');self.assertEqual(len(v['rejected']),1);self.assertFalse(v['accepted'])
    def test_resume_and_tamper(self):
        out=self.root/'journal';runner=lambda paths:encoded([dict(file=Path(q).name,lines=[]) for q in paths]);v=i.collect(self.s,self.r,self.folder,out,runner=runner);self.assertEqual(v,i.collect(self.s,self.r,self.folder,out,runner=lambda _:self.fail('Repeated capture')));(out/'batch_0000.json').write_text('[]')
        with self.assertRaises(ValueError):i.collect(self.s,self.r,self.folder,out,runner=runner)
    def test_conflicting_error(self):
        self.rows[0].update(error='failure',lines=[dict(text='x',box=[0,0,1,1],confidence=.8)])
        with self.assertRaises(ValueError):i.import_results(self.s,self.p,self.rows,'fixture')

HEADER='level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext\n'
PAGE='1\t1\t0\t0\t0\t0\t0\t0\t100\t100\t-1\t\n'
WORD='5\t1\t1\t1\t1\t1\t10\t20\t20\t10\t90\tBlue\n'
WORD2='5\t1\t1\t1\t1\t2\t32\t20\t30\t10\t80\tFalcon\n'
class V116(unittest.TestCase):
    files=[dict(file='q.png',size=[100,100])]
    def test_join(self):
        a=t.decode_tsv((HEADER+PAGE+WORD+WORD2).encode(),self.files)[0]['lines'][0];self.assertEqual(a,dict(text='Blue Falcon',confidence=.8,box=[.1,.2,.62,.3]))
    def test_empty_page(self):self.assertEqual(t.decode_tsv((HEADER+PAGE).encode(),self.files)[0]['lines'],[])
    def test_missing_page(self):
        with self.assertRaises(ValueError):t.decode_tsv(HEADER.encode(),self.files)
    def test_wrong_size(self):
        with self.assertRaises(ValueError):t.decode_tsv((HEADER+PAGE).encode(),[dict(file='q.png',size=[50,100])])
    def test_invalid_confidence(self):
        with self.assertRaises(ValueError):t.decode_tsv((HEADER+PAGE+WORD.replace('\t90\t','\t999\t')).encode(),self.files)
    def test_outside_box(self):
        with self.assertRaises(ValueError):t.decode_tsv((HEADER+PAGE+WORD.replace('\t10\t20\t20\t10\t','\t95\t20\t20\t10\t')).encode(),self.files)

class V117(unittest.TestCase):
    def setUp(self):
        self.blob,self.s,self.r=pair();self.p=dict(source_sha256=self.s['source_sha256'],width=320,height=240,regions=[dict(id='Q001',rect=[0,0,320,240])],files=[dict(file='Q001_0.png',region='Q001',rotation_ccw=0)]);self.rows=[dict(file='Q001_0.png',lines=[])]
    def execute(self):return x.reconcile(self.s,self.p,self.rows,i.import_results(self.s,self.p,self.rows,'fixture'))
    def line(self,text,box,confidence=.9):self.rows[0]['lines'].append(dict(text=text,box=box,confidence=confidence))
    def test_duplicate(self):
        self.line('Blue Falcon',[.1,.1,.4,.15]);m,a=self.execute();self.assertEqual(m,self.s);self.assertEqual(a['counts']['correlated_duplicate'],1)
    def test_distant_same_name(self):
        self.line('Blue Falcon',[.5,.1,.8,.15]);m,a=self.execute();self.assertEqual(a['added'],1);self.assertEqual(m['observations'][:3],self.s['observations'])
    def test_same_location_new_text(self):
        self.line('Other Model',[.1,.1,.4,.15]);self.assertEqual(self.execute()[1]['added'],1)
    def test_low_and_short(self):
        self.line('Other Model',[.1,.1,.4,.15],.3);self.line('ABC',[.1,.1,.4,.15]);self.assertEqual(self.execute()[1]['added'],0)
    def test_new_duplicate(self):
        self.line('Other Model',[.1,.1,.4,.15]);self.line('Other Model',[.1,.1,.4,.15],.8);self.assertEqual(self.execute()[1]['added'],1)
    def test_receipt_tamper(self):
        p=i.import_results(self.s,self.p,self.rows,'fixture');p['clipped']=99
        with self.assertRaises(ValueError):x.reconcile(self.s,self.p,self.rows,p)

class V118(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.cat=Path(self.tmp.name)/'cat.csv';self.cat.write_text('name,source,status,reason\nBlue Falcon,test,eligible,\nOther Model,test,eligible,\n');self.blob,self.s,self.r=pair();self.p=dict(source_sha256=self.s['source_sha256'],width=320,height=240,regions=[dict(id='Q001',rect=[0,0,320,240])],files=[dict(file='Q001_0.png',region='Q001',rotation_ccw=0)]);self.rows=[dict(file='Q001_0.png',lines=[])];self.ref=dict(schema='jarvis-label-reference-v42',kind='development',source_sha256=digest(self.blob),photo_sha256=digest(self.blob),width=320,height=240,rows=[dict(id='R1',box=[.05,.05,.45,.2],expected='Blue Falcon')])
    def tearDown(self):self.tmp.cleanup()
    def execute(self):return r.compare(self.s,self.p,self.rows,i.import_results(self.s,self.p,self.rows,'fixture'),self.blob,self.ref,self.cat)
    def test_empty_replay(self):
        v=self.execute();self.assertEqual(v['before'],v['after']);self.assertFalse(v['automatic_promotion']);self.assertFalse(v['independence_verified'])
    def test_reference_mismatch(self):
        self.ref['photo_sha256']='0'*64
        with self.assertRaises(ValueError):self.execute()
    def test_labels_do_not_rank(self):
        v=self.execute();self.ref['rows'][0]['expected']='Other Model';w=self.execute();self.assertEqual(v['before_report'],w['before_report']);self.assertEqual(v['after_report'],w['after_report'])
    def test_new_read(self):
        self.rows[0]['lines']=[dict(text='Other Model',box=[.5,.4,.8,.45],confidence=.95)];v=self.execute();self.assertEqual(v['audit']['added'],1)

class V119(unittest.TestCase):
    def setUp(self):
        self.now='2026-12-11T09:00:00+01:00';self.policy=dict(phrases=['Hot Wheels Sammlung','Sammlungsauflösung'],max_total_cents=5000,min_quantity=10,within_seconds=3600,max_snapshot_age_seconds=300);self.row=dict(id='123456789012',url='https://www.ebay.de/itm/123456789012',title='Hot Wheels Sammlung',format='auction',status='active',currency='EUR',bid_cents=4000,shipping_cents=500,declared_quantity=25,ends_at='2026-12-11T09:30:00+01:00');self.snap=dict(schema='jarvis-auction-snapshot-v119',captured_at='2026-12-11T08:59:00+01:00',source='synthetic_fixture',rows=[self.row])
    def execute(self,prior=None):return a.evaluate(self.snap,self.policy,self.now,prior)
    def test_good(self):
        v=self.execute();self.assertTrue(v['rows'][0]['eligible']);self.assertEqual(v['rows'][0]['current_total_cents'],4500);self.assertFalse(v['notifications_sent'])
    def test_unknown_shipping(self):
        self.row['shipping_cents']=None;self.assertFalse(self.execute()['rows'][0]['eligible'])
    def test_unknown_quantity(self):
        self.row['declared_quantity']=None;self.assertFalse(self.execute()['rows'][0]['eligible'])
    def test_fixed(self):
        self.row['format']='fixed';self.assertFalse(self.execute()['rows'][0]['eligible'])
    def test_expired(self):
        self.row['ends_at']=self.now;self.assertFalse(self.execute()['rows'][0]['eligible'])
    def test_stale(self):
        self.snap['captured_at']='2026-12-11T08:00:00+01:00'
        with self.assertRaises(ValueError):self.execute()
    def test_diff(self):
        prior=copy.deepcopy(self.snap);prior['captured_at']='2026-12-11T08:58:00+01:00';prior['rows'][0]['bid_cents']=3000;v=self.execute(prior);self.assertEqual(v['rows'][0]['changed_fields'],['bid_cents']);self.assertEqual(v['rows'][0]['change'],'changed')
    def test_missing_not_sold(self):
        prior=copy.deepcopy(self.snap);prior['captured_at']='2026-12-11T08:58:00+01:00';self.snap['rows']=[];v=self.execute(prior);self.assertEqual(v['missing_from_snapshot'],[self.row['id']]);self.assertFalse(v['source_verified'])
    def test_invalid_url(self):
        self.row['url']='https://example.com/itm/'+self.row['id']
        with self.assertRaises(ValueError):self.execute()
    def test_currency(self):
        self.row['currency']='USD'
        with self.assertRaises(ValueError):self.execute()
    def test_duplicate(self):
        self.snap['rows'].append(copy.deepcopy(self.row))
        with self.assertRaises(ValueError):self.execute()
    def test_tz(self):
        self.row['ends_at']='2026-12-11T08:30:00Z';self.assertTrue(self.execute()['rows'][0]['eligible'])
    def test_unrelated_collection(self):
        self.row['title']='Märklin Sammlungsauflösung';self.assertFalse(self.execute()['rows'][0]['eligible'])
    def test_umlaut(self):
        self.row['title']='Hot Wheels Sammlungsauflösung';self.assertTrue(self.execute()['rows'][0]['eligible'])

if __name__=='__main__':unittest.main()
