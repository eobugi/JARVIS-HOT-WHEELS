import copy,tempfile,unittest
from pathlib import Path
from app import purchase_snapshot as p, research_session as s, unowned_lot as u
from app.profit import Costs
from app.ui import Data, UI
from test_unowned_lot_v6 import lot,resolve
from test_research_portfolio import real_scope,DAY

class SnapshotTests(unittest.TestCase):
    def setUp(self):
        l=lot();resolve(l['rows'][0]);resolve(l['rows'][1]);resolve(l['rows'][2],color='white');self.s=s.start(l,True);self.key=u.queue(l,True)[0]['identity'];self.s=s.record(self.s,self.key,real_scope(),['2','10'],True);self.cost=Costs('25','0','0','10','0','.30','0','0')
    def packet(self,**kw):
        a=dict(session=self.s,as_of=DAY,costs=self.cost,days=90,sell='100',discount='0',confirmed=True);a.update(kw);return p.create(**a)
    def test_roundtrip(self):
        x=self.packet();self.assertEqual(p.load(p.export(x)),x);self.assertEqual(x['result']['coverage']['subtotal'],'9.06');self.assertEqual(x['result']['decision_status'],'partial_scenario');self.assertEqual(x['result']['forecast']['profit_before_tax_eur'],'-17.46')
    def test_tamper(self):
        x=self.packet();x['result']['forecast']['profit_before_tax_eur']='100';self.assertRaises(ValueError,p.export,x)
    def test_cost_tamper(self):
        x=self.packet();x['assumptions']['costs']['purchase']='0.00';self.assertRaises(ValueError,p.export,x)
    def test_session_tamper(self):
        x=self.packet();x['session']['reports'][self.key]['raw']='invented';self.assertRaises(ValueError,p.export,x)
    def test_stale(self):
        x=self.packet();n=p.refresh(x,'2026-12-20');self.assertEqual(n['result']['coverage']['priced'],0);self.assertIsNone(n['result']['forecast']['max_purchase_eur']);self.assertEqual(n['result']['decision_status'],'no_priced_sales');self.assertEqual(x['result']['coverage']['priced'],2)
    def test_backward(self):self.assertRaises(ValueError,p.refresh,self.packet(),'2026-12-07')
    def test_zero_sold(self):self.assertIsNone(self.packet(sell='0')['result']['forecast']['max_purchase_eur'])
    def test_unconfirmed(self):self.assertRaises(ValueError,self.packet,confirmed=False)
    def test_percentage(self):self.assertRaises(ValueError,self.packet,discount='101')
    def test_isolation(self):
        x=self.packet();x['session']['reports'].clear();self.assertTrue(self.s['reports'])
    def test_ui(self):
        with tempfile.TemporaryDirectory() as t:
            d=Data(Path(t)/'db',Path(t)/'photos');ui=UI(d,'x')
            try:
                x=self.packet();b=p.export(x);self.assertIn('Odtwórz scenariusz zakupu',ui.page('/lot-preview').decode());h=ui.action('snapshot-load',{},[b])[2];self.assertIn('9.06',h);self.assertIn('Pobierz scenariusz',h);f={'snapshot':[b.decode()],'as_of':['2026-12-20']};self.assertEqual(ui.action('snapshot-export',f,[])[2],b);self.assertIn('Brak dostępnego pułapu',ui.action('snapshot-refresh',f,[])[2]);self.assertFalse(d.catalog.all())
                a=self.packet()['assumptions'];form={k:[str(v)] for k,v in a['costs'].items()};form.update(session=[s.export(self.s).decode()],as_of=[DAY],days=['90'],sell_percent=['100'],discount_percent=['0']);self.assertRaises(ValueError,ui.action,'session-forecast',form,[]);form['confirmed']=['yes'];self.assertIn('Pobierz scenariusz',ui.action('session-forecast',form,[])[2])
            finally:d.close()
