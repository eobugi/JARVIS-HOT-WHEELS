import copy,json,tempfile,unittest,sqlite3
from pathlib import Path
from contextlib import closing
from jarvis_hw import market_panel_v359 as m
from jarvis_hw.transfer import encoded
from jarvis_hw.workflow import digest
import test_v350_354 as f
import test_v320_324 as s
import test_v325_329 as c
from test_v330_334 import POL
class Base(f.Base):
    def setUp(self):
        super().setUp();self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.db=Path(self.tmp.name)/'history.db';m.initialize(self.db)
    def build(self,prior=None,bundles=None):return m.build(self.c,prior,self.reviews(),bundles or {},f.NOW,s.C,s.P,c.P,POL,5000)
    def cycle(self,capture=None,reviews=None):
        if capture is not None:self.c=capture
        return m.cycle(self.db,self.c,self.reviews() if reviews is None else reviews, {}, f.NOW,s.C,s.P,c.P,POL,5000)
    def count(self,table):
        with closing(sqlite3.connect(self.db)) as db:return db.execute('SELECT count(*) FROM '+table).fetchone()[0]
class V355(Base):
    def test_fixed(self):self.assertEqual(m.ranking(self.build())[0]['kind'],'fixed')
    def test_mixed(self):
        snap,b,now=s.fixture(i=123456789013);self.c['snapshot']['captured_at']=snap['captured_at'];self.c['snapshot']['rows']+=snap['rows'];r=m.build(self.c,None,self.reviews(),{'123456789013':b},now,s.C,s.P,c.P,POL,5000);self.assertEqual({x['kind'] for x in m.ranking(r)},{'fixed','auction'})
    def test_unbound(self):self.assertRaises(ValueError,self.build,None,{f.ID:{}})
class V356(Base):
    def test_persistence(self):
        self.cycle();self.assertEqual(self.count('cycles'),1);self.assertEqual(self.count('observed'),1)
    def test_missing(self):self.db.unlink();self.assertRaises(ValueError,self.cycle);self.assertFalse(self.db.exists())
    def test_existing(self):self.assertRaises(FileExistsError,m.initialize,self.db)
    def test_replay(self):self.cycle();self.assertRaises(ValueError,self.cycle);self.assertEqual(self.count('cycles'),1)
class V357(Base):
    def test_reappearance(self):
        self.cycle(f.capture(f.item(),at='2026-12-11T08:58:10Z'));self.cycle(f.capture(at='2026-12-11T08:58:20Z'),{});r=self.cycle(f.capture(f.item(),at=f.CAP));self.assertEqual(len(r['suppressed']),1);self.assertEqual(r['proposed'],[])
    def test_scope(self):self.cycle(f.capture(f.item(),at=f.OLD));self.assertRaises(ValueError,self.cycle,f.capture(f.item(),scope='another'));self.assertEqual(self.count('cycles'),1)
    def test_capture_history(self):
        self.cycle(f.capture(f.item('8'),at=f.OLD));self.cycle(f.capture(f.item()));self.assertEqual(self.count('cycles'),2)
        with closing(sqlite3.connect(self.db)) as db:self.assertEqual([json.loads(r[0])['snapshot']['rows'][0]['bid_cents'] for r in db.execute('SELECT capture FROM cycles ORDER BY at')],[800,400])
class V358(Base):
    def test_oscillation(self):
        for at,price in [('08:58:05','8'),('08:58:15','4'),('08:58:25','8'),('08:58:35','4'),('08:58:45','3')]:
            r=self.cycle(f.capture(f.item(price),at='2026-12-11T'+at+'Z'))
        self.assertEqual(self.count('proposals'),2);self.assertEqual(len(r['proposed']),1)
    def test_baseline(self):self.assertEqual(self.cycle()['proposed'],[])
    def test_drop(self):self.cycle(f.capture(f.item('8'),at=f.OLD));r=self.cycle(f.capture(f.item()));self.assertEqual(len(r['proposed']),1);self.assertFalse(r['notifications_sent'])
class V359(Base):
    def test_render(self):self.assertIn('Kup teraz',m.render(self.build()));self.assertIn('12.00 EUR',m.render(self.build()))
    def test_escape(self):self.c=f.capture(f.item(title='Hot Wheels <script>'));self.assertNotIn('<script>',m.render(self.build()))
    def test_live(self):r=self.build();r['live_network']=True;self.assertRaises(ValueError,m.render,r)
    def test_export_saved(self):
        expected=self.cycle();self.assertEqual(m.saved_report(self.db,f.CAP),expected)
        out=Path(self.tmp.name)/'panel.html';args=['export','--journal',str(self.db),'--captured-at',f.CAP,'--html',str(out)];m.main(args);self.assertIn('V359',out.read_text());self.assertRaises(FileExistsError,m.main,args)
