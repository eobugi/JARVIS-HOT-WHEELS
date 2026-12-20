import copy,json,tempfile,unittest,subprocess,sys
from pathlib import Path
import test_v320_324 as s
import test_v325_329 as c
from test_v330_334 import POL
from jarvis_hw import business_panel_v339 as p
class Base(unittest.TestCase):
    def setUp(self):self.snap,self.b,self.now=s.fixture();self.bundles={self.snap['rows'][0]['id']:self.b}
    def build(self):return p.build(self.snap,s.P,c.P,self.bundles,self.now,s.C,POL)
class V335(Base):
    def test_one_snapshot(self):
        r=self.build();self.assertEqual(r['snapshot_sha256'],r['single']['snapshot_sha256']);self.assertEqual(r['snapshot_sha256'],r['collection']['snapshot_sha256']);self.assertEqual(r['intents'][0]['listing_id'],self.snap['rows'][0]['id'])
    def test_no_side_effect(self):
        before=copy.deepcopy((self.snap,self.bundles));r=self.build();self.assertEqual(before,(self.snap,self.bundles));self.assertTrue(all(r[k] is False for k in ('live_network','notifications_sent','automatic_bid','monitor_started','source_verified')))
    def test_stale(self):self.now='2026-12-11T09:05:00+01:00';self.assertRaises(ValueError,self.build)
class V336(Base):
    def test_summary(self):self.assertEqual(p.summary(self.build()),dict(listings=1,single=1,full=0,partial=0,review=0,intents=1))
    def test_partial(self):
        self.snap,self.b,self.now=c.fixture();self.bundles={self.snap['rows'][0]['id']:self.b};r=self.build();self.assertEqual(p.summary(r)['partial'],1);self.assertEqual(p.summary(r)['full'],0)
    def test_missing(self):self.bundles={};r=self.build();self.assertEqual(p.summary(r)['review'],1);self.assertEqual(p.summary(r)['intents'],0)
class V337(Base):
    def test_evidence(self):
        r=p.comparisons(self.build()['single']['ranked'][0])[0];self.assertEqual(r['samples'],3);self.assertEqual(r['prices']['low'],'20.00');self.assertEqual(len(r['sales']),3)
    def test_partial_comparisons(self):
        self.snap,self.b,self.now=c.fixture();self.bundles={self.snap['rows'][0]['id']:self.b};r=self.build()['collection']['ranked_partial'][0];self.assertEqual(len(p.comparisons(r)),2);self.assertEqual(r['valuation']['priced'],2)
    def test_unpriced(self):self.bundles={};self.assertEqual(p.comparisons(self.build()['single']['review_queue'][0]),[])
class V338(Base):
    def test_html(self):
        h=p.render(self.build());self.assertIn('12,00 €',h);self.assertIn('DANE TESTOWE',h);self.assertIn('NIE WYSŁANO',h);self.assertIn('Cash Register',h);self.assertIn('0–7 dni',h);self.assertNotIn('<script',h);self.assertIn('href="#alarms"',h)
    def test_escape(self):
        self.snap['rows'][0]['title']='Hot Wheels Supra <script>alert(1)</script>';self.bundles={};h=p.render(self.build());self.assertNotIn('<script>',h);self.assertIn('&lt;script&gt;',h)
    def test_live_rejected(self):r=self.build();r['live_network']=True;self.assertRaises(ValueError,p.render,r)
    def test_missing_empty(self):self.bundles={};h=p.render(self.build());self.assertIn('Brak zweryfikowanego opisu',h);self.assertIn('Brak propozycji alarmów',h)
class V339(Base):
    def test_cli(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);out=root/'panel.html';args=[sys.executable,'-B','-m','jarvis_hw.business_panel_v339','--now',self.now,'--out',str(out)]
            for k,v in [('snapshot',self.snap),('single-policy',s.P),('collection-policy',c.P),('bundles',self.bundles),('costs',s.C),('alarm-policy',POL)]:
                f=root/(k+'.json');f.write_text(json.dumps(v));args+=['--'+k,str(f)]
            r=subprocess.run(args,capture_output=True);self.assertEqual(r.returncode,0,r.stderr);old=out.read_bytes();self.assertIn(b'V339',old);self.assertNotEqual(subprocess.run(args,capture_output=True).returncode,0);self.assertEqual(old,out.read_bytes())
    def test_json(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);out=root/'r.json';args=['--now',self.now,'--out',str(out),'--format','json']
            for k,v in [('snapshot',self.snap),('single-policy',s.P),('collection-policy',c.P),('bundles',self.bundles),('costs',s.C),('alarm-policy',POL)]:
                f=root/(k+'.json');f.write_text(json.dumps(v));args+=['--'+k,str(f)]
            p.main(args);self.assertFalse(json.loads(out.read_bytes())['notifications_sent'])
