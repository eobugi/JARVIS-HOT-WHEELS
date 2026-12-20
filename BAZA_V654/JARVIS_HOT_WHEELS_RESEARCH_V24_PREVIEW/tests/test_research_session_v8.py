import unittest,tempfile,json
from pathlib import Path
from app import research_session as s, unowned_lot as u
from app.ui import Data,UI
from app.profit import Costs
from test_unowned_lot_v6 import lot,resolve
from test_research_portfolio import real_scope,DAY

class V8(unittest.TestCase):
    def setUp(self):
        l=lot();resolve(l['rows'][0]);resolve(l['rows'][1]);resolve(l['rows'][2],color='white');self.s=s.start(l,True);self.q=u.queue(l,True);self.k=self.q[0]['identity'];self.other=self.q[1]['identity'];self.raw=real_scope()
    def saved(self):return s.record(self.s,self.k,self.raw,['2','10'],True)
    def test_group_priority(self):self.assertEqual(s.overview(self.s,DAY)['next']['identity'],self.k)
    def test_replay_roundtrip(self):
        x=self.saved();self.assertEqual(s.load(s.export(x)),x);self.assertEqual(s.overview(x,DAY)['coverage']['subtotal'],'9.06');self.assertEqual(s.overview(x,DAY)['next']['identity'],self.other)
    def test_immutable(self):self.saved();self.assertFalse(self.s['reports'])
    def test_confirm(self):
        with self.assertRaises(ValueError):s.record(self.s,self.k,self.raw,['2','10'],False)
    def test_no_replace_without_confirm(self):
        with self.assertRaises(ValueError):s.record(self.saved(),self.k,self.raw,['2','10'],True)
        self.assertEqual(self.saved(),s.record(self.saved(),self.k,self.raw,['2','10'],True,True))
    def test_tamper(self):
        x=self.saved();x['reports'][self.k]['review']['weighted_mean_item_eur']='99.99'
        with self.assertRaises(ValueError):s.export(x)
    def test_defer_and_reopen(self):
        x=s.defer(self.s,self.k,'Brak odpowiedniego wyniku');self.assertEqual(s.overview(x,DAY)['next']['identity'],self.other);self.assertEqual(s.overview(x,DAY)['coverage']['priced'],0);self.assertEqual(s.reopen(x,self.k,True),self.s)
    def test_cannot_defer_report(self):
        with self.assertRaises(ValueError):s.defer(self.saved(),self.k,'test')
    def test_stale(self):self.assertEqual(s.overview(self.saved(),'2026-12-20')['tasks'][0]['status'],'needs_review')
    def test_invalid_key(self):
        with self.assertRaises(ValueError):s.preview(self.s,'x',self.raw)
    def test_missing_filters(self):
        x=s.record(self.s,self.k,real_scope(filters=False),['2','10'],True);self.assertEqual(s.overview(x,DAY)['coverage']['priced'],0)
    def test_forecast(self):
        r=s.forecast(self.saved(),DAY,True,Costs('25','0','0','10','0','.30','0','0'),90,'100','0');self.assertEqual(r['assumed_sold'],2);self.assertEqual(r['unpriced'],1);self.assertEqual(r['unresolved'],1)
    def test_ui(self):
        with tempfile.TemporaryDirectory() as t:
            d=Data(Path(t)/'db',Path(t)/'photos');ui=UI(d,'x')
            try:
                self.assertIn('Wznów sesję V8',ui.page('/lot-preview').decode());_,_,h=ui.action('session-start',{'lot':[u.encode(self.s['lot']).decode()]},[]);self.assertIn('Następne zadanie',h)
                f={'session':[s.export(self.s).decode()],'as_of':[DAY],'task':[self.k],'research_text':[self.raw],'row':['2','10'],'confirmed':['yes']};_,_,h=ui.action('session-preview',f,[]);self.assertIn('Sprawdź wiersze',h);_,_,h=ui.action('session-record',f,[]);self.assertIn('9.06',h)
                f['session']=[s.export(self.saved()).decode()];p,_,b=ui.action('session-export',f,[]);self.assertEqual(p,'download');self.assertEqual(s.load(b),self.saved());_,_,h=ui.action('session-load',{},[b]);self.assertIn('Sesja badań V8',h);self.assertFalse(d.catalog.all());self.assertFalse(d.comps.all())
            finally:d.close()
