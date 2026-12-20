import unittest,copy,tempfile,csv,io
from pathlib import Path
from app import research_session as s, unowned_lot as u
from app.ui import Data,UI
from test_unowned_lot_v6 import lot,resolve
from test_research_portfolio import real_scope,DAY

class V9(unittest.TestCase):
    def setUp(self):
        l=lot();resolve(l['rows'][0]);resolve(l['rows'][1]);resolve(l['rows'][2],color='white');self.k=u.queue(l,True)[0]['identity'];self.raw=real_scope();self.s=s.record(s.start(l,True),self.k,self.raw,['2','10'],True)
    def edit(self):return copy.deepcopy(self.s['lot'])
    def test_correct_new_unit(self):
        l=self.edit();resolve(l['rows'][3]);n,c=s.correction(self.s,l,True);self.assertEqual(s.overview(n,DAY)['coverage']['subtotal'],'13.59');self.assertEqual(s.overview(self.s,DAY)['coverage']['subtotal'],'9.06')
    def test_correct_anchor(self):
        l=self.edit();l['rows'][0].update(status='unresolved');n,c=s.correction(self.s,l,True);self.assertEqual(s.overview(n,DAY)['coverage']['subtotal'],'4.53');self.assertEqual(n['reports'][self.k]['sku'],l['rows'][1]['id']);self.assertEqual(s.load(s.export(n)),n)
    def test_changed_identity(self):
        l=self.edit();l['rows'][0]['color']='white';l['rows'][1]['color']='white';n,c=s.correction(self.s,l,True);self.assertFalse(n['reports']);self.assertIn('removed_report',[x['action'] for x in c]);self.assertEqual(s.overview(n,DAY)['coverage']['priced'],0)
    def test_no_remove_region(self):
        l=self.edit();l['rows'].pop();self.assertRaises(ValueError,s.correction,self.s,l,True)
    def test_ocr_immutable(self):
        l=self.edit();l['rows'][0]['ocr_model']='fake';self.assertRaises(ValueError,s.correction,self.s,l,True)
    def test_confirmation(self):self.assertRaises(ValueError,s.correction,self.s,self.edit(),False)
    def test_discard(self):
        self.assertRaises(ValueError,s.discard,self.s,self.k,False);n=s.discard(self.s,self.k,True);self.assertEqual(s.overview(n,DAY)['next']['identity'],self.k);self.assertIn(self.k,self.s['reports'])
    def test_compare(self):
        c=s.compare(self.s,self.k,self.raw,['2','10'],DAY,True);self.assertEqual(c['overlap'],2);self.assertEqual(c['proposed_subtotal'],'9.06');self.assertEqual(c['previous_subtotal'],'9.06')
    def test_compare_invalid_market(self):
        c=s.compare(self.s,self.k,real_scope(filters=False),['2','10'],DAY,True);self.assertIsNone(c['proposed']['estimate']);self.assertEqual(c['previous']['estimate'],'4.53')
    def test_csv(self):
        rows=list(csv.reader(io.StringIO(s.export_tasks(self.s,DAY).decode('utf-8-sig')),delimiter=';'));self.assertEqual(len(rows),3);self.assertEqual(rows[1][7],'4.53');self.assertEqual(rows[2][7],'')
    def test_ui(self):
        with tempfile.TemporaryDirectory() as t:
            d=Data(Path(t)/'db',Path(t)/'photos');ui=UI(d,'x');f={'session':[s.export(self.s).decode()],'as_of':[DAY],'task':[self.k],'research_text':[self.raw],'row':['2','10'],'confirmed':['yes']}
            try:
                self.assertIn('Popraw rozpoznanie',ui.session_work(self.s,DAY));self.assertIn('session-correct',ui.action('session-edit',f,[])[2]);self.assertEqual(ui.action('session-csv',f,[])[0],'download-research');self.assertIn('session-compare',ui.action('session-preview',f,[])[2]);self.assertIn('9.06',ui.action('session-compare',f,[])[2]);self.assertIn('0.00',ui.action('session-discard',f,[])[2]);self.assertFalse(d.catalog.all())
                l=self.edit();l['rows'][0]['status']='unresolved';f['lot']=[u.encode(l).decode()]
                for i,r in enumerate(l['rows'],1):
                    for k in (*u.FIELDS,'status','duplicate_of'):f[f'r{i}_{k}']=[r[k]]
                self.assertIn('4.53',ui.action('session-correct',f,[])[2])
            finally:d.close()
