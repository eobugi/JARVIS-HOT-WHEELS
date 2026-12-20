import copy, json, sqlite3, base64
from pathlib import Path
from contextlib import closing
from jarvis_hw import review_monitor_v384 as m, market_panel_v359 as panel, market_changes_v354 as market, market_data_v364 as vault
from test_v365_369 import MonitorBase
from test_v375_379 import small,dec,CAR
from test_v61 import row,csv_rows
import test_v350_354 as f
import test_v320_324 as s
import test_v325_329 as c

class Base(MonitorBase):
    def setUp(self):
        super().setUp();self.registry=Path(self.tmp.name)/'identity.db';m.initialize(self.registry);self.d=small();self.decision=dec(self.d,**CAR)
    def reg(self,cap=None,**kw):
        return m.register(self.registry,cap or self.c,f.ID,self.d,self.decision,f.NOW,**dict({'listing_confirmed':True},**kw))
    def confirm(self,cap,id=f.ID,now=f.NOW):
        return {id:dict(m.confirmation_template(self.registry,cap,id,now),confirmed_same_contents=True,confirmed_active=True,confirmed_shipping=True)}
    def cycle_new(self,cap,conf,**kw):
        return m.cycle(self.registry,self.j,self.db,cap,conf,kw.pop('now',f.NOW),s.C,s.P,c.P,self.policy,5000,mode='simulation',**kw)
class V380(Base):
    def test_register(self):
        h=self.reg();self.assertEqual(m.lookup(self.registry,f.ID),h);self.assertEqual(h['record']['lot']['rows'][0]['casting'],'Toyota Supra')
    def test_no_consent(self):self.assertRaises(ValueError,self.reg,listing_confirmed=False)
    def test_pending(self):
        self.decision=dec(self.d);self.assertRaises(ValueError,self.reg)
    def test_quantity(self):
        cap=copy.deepcopy(self.c);cap['snapshot']['rows'][0]['declared_quantity']=2;self.assertRaises(ValueError,self.reg,cap)
class V381(Base):
    def test_revision(self):
        h=self.reg();self.decision=dec(self.d,**dict(CAR,color='blue'));h2=self.reg(expected_previous=h['sha256']);self.assertEqual(h2['record']['revision'],2);self.assertEqual(h2['record']['previous_sha256'],h['sha256']);self.assertRaises(ValueError,self.reg,expected_previous=h['sha256'])
    def test_tamper(self):
        self.reg()
        with closing(sqlite3.connect(self.registry)) as db,db:db.execute("UPDATE identity SET sha='bad'")
        self.assertRaises(ValueError,m.lookup,self.registry,f.ID)
    def test_missing(self):
        self.registry.unlink();self.assertRaises(ValueError,m.lookup,self.registry,f.ID);self.assertFalse(self.registry.exists())
    def test_no_overwrite(self):self.reg();self.assertRaises(FileExistsError,m.initialize,self.registry)
class V382(Base):
    def test_price_change(self):
        self.reg(f.capture(f.item('8'),at=f.OLD));conf=self.confirm(self.c);reviews,b=m.resolve(self.registry,self.c,conf,f.NOW);self.assertEqual(reviews[f.ID]['lot']['rows'][0]['code'],'CFH90');self.assertEqual(b,{})
    def test_default_no_consent(self):
        self.reg();self.assertRaises(ValueError,m.resolve,self.registry,self.c,{f.ID:m.confirmation_template(self.registry,self.c,f.ID,f.NOW)},f.NOW)
    def test_stale_confirmation(self):
        self.reg();self.assertRaises(ValueError,m.resolve,self.registry,f.capture(f.item('5')),self.confirm(self.c),f.NOW)
    def test_changed_title(self):
        self.reg();self.assertRaises(ValueError,self.confirm,f.capture(f.item(title='Hot Wheels Porsche')))
    def test_changed_revision(self):
        h=self.reg();conf=self.confirm(self.c);self.reg(expected_previous=h['sha256']);self.assertRaises(ValueError,m.resolve,self.registry,self.c,conf,f.NOW)
class V383(Base):
    def test_fixed_cycle(self):
        self.reg();r=self.cycle_new(self.c,self.confirm(self.c));self.assertEqual(panel.ranking(r)[0]['valuation']['forecast']['profit_before_tax_eur'],'12.00');self.assertFalse(r['notifications_sent'])
    def test_no_confirmation(self):
        self.reg();r=self.cycle_new(self.c,{});self.assertEqual(panel.ranking(r),[])
    def test_auction(self):
        snap,b,now=s.fixture();ev=b['evidence'];raw=base64.b64decode(ev['raw_b64']);cap=market.intake(raw,ev['captured_at'],now,'synthetic_fixture','auction-test');m.register(self.registry,cap,f.ID,self.d,self.decision,now,listing_confirmed=True);conf=self.confirm(cap,now=now);r=self.cycle_new(cap,conf,now=now,auction_evidence={f.ID:ev});self.assertEqual(panel.ranking(r)[0]['kind'],'auction');self.assertEqual(panel.ranking(r)[0]['valuation']['forecast']['profit_before_tax_eur'],'12.00')
    def test_missing_auction_evidence(self):
        snap,b,now=s.fixture();ev=b['evidence'];cap=market.intake(base64.b64decode(ev['raw_b64']),ev['captured_at'],now,'synthetic_fixture','auction-test');m.register(self.registry,cap,f.ID,self.d,self.decision,now,listing_confirmed=True);self.assertRaises(ValueError,m.resolve,self.registry,cap,self.confirm(cap,now=now),now)
class V384(Base):
    def test_two_cycles(self):
        old=f.capture(f.item('8'),at=f.OLD);self.reg(old);self.cycle_new(old,self.confirm(old));r=self.cycle_new(self.c,self.confirm(self.c));self.assertEqual(len(r['proposed']),1);self.assertEqual(r['proposed'][0]['event'],'total_price_drop');self.assertEqual(self.count('cycles'),2);self.assertFalse(r['live_network'])
    def test_cli_template(self):
        self.reg();p=Path(self.tmp.name)/'capture.json';p.write_text(json.dumps(self.c));import io,contextlib
        out=io.StringIO()
        with contextlib.redirect_stdout(out):m.main(['template','--registry',str(self.registry),'--capture',str(p),'--id',f.ID,'--now',f.NOW])
        self.assertFalse(json.loads(out.getvalue())['confirmed_same_contents'])
