import csv,io,tempfile,unittest,threading,re
from decimal import Decimal
from pathlib import Path
from urllib.request import build_opener,ProxyHandler,Request
from urllib.parse import urlencode
from app import trial,lot_results,ledger_export,stocktake,period_report,gui_backup
from app.ui import Data,LocalServer,NAV
from app.audit import inspect
class Operations45(unittest.TestCase):
 def setUp(self):
  self.t=tempfile.TemporaryDirectory();self.root=Path(self.t.name)/'data';self.root.mkdir();trial.seed(self.root);self.d=Data(self.root/'catalog.sqlite3',self.root/'photos',True)
 def tearDown(self):self.d.close();self.t.cleanup()
 def second(self):
  self.d.stock.record_listed('TEST-02','TEST-LISTING2','2026-01-02','RECORD_EXISTING_LISTING');self.d.monitor.sale('LINE2','TEST-02','2026-01-04','test','7','0','1','0','0','0','RECORD_ACTUAL_SALE')
 def test_package(self):
  self.second();self.d.dispatch.mark_package('P1',['TEST-LINE','LINE2'],'2026-01-05',True);self.assertEqual(len(self.d.dispatch.packages()),2);self.assertTrue(all(r['status']=='sent' for r in self.d.dispatch.rows()))
 def test_package_atomic(self):
  self.second()
  for lines,day,ok in [(['TEST-LINE','LINE2'],'2026-01-03',True),(['TEST-LINE','missing'],'2026-01-05',True),(['TEST-LINE','TEST-LINE'],'2026-01-05',True),(['TEST-LINE','LINE2'],'2026-01-05',False)]:
   with self.assertRaises(ValueError):self.d.dispatch.mark_package('P1',lines,day,ok)
  self.assertEqual(self.d.dispatch.packages(),[]);self.assertTrue(all(r['status']=='pending' for r in self.d.dispatch.rows()))
 def test_package_refund(self):
  self.second();self.d.monitor.adjustment('A','LINE2','2026-01-04','test','7','0','0');self.assertRaises(ValueError,self.d.dispatch.mark_package,'P1',['TEST-LINE','LINE2'],'2026-01-05',True);self.assertEqual(self.d.dispatch.packages(),[])
 def test_correction(self):
  self.d.dispatch.mark_sent('TEST-LINE','2026-01-04',True);self.d.dispatch.correct('C1','TEST-LINE','2026-01-05','wrong date',True);self.d.dispatch.correct('C2','TEST-LINE','','wrong record',True);self.assertEqual(self.d.dispatch.rows()[0]['status'],'pending');self.assertEqual(len(self.d.dispatch.history()),2);self.assertEqual(self.d.dispatch.history()[0][2:4],('2026-01-04','2026-01-05'))
 def test_correction_refusals(self):
  self.d.dispatch.mark_sent('TEST-LINE','2026-01-04',True)
  for date,confirmed in [('2026-01-02',True),('2026-01-04',True),('',False)]:self.assertRaises(ValueError,self.d.dispatch.correct,'C','TEST-LINE',date,'test',confirmed)
  self.assertEqual(self.d.dispatch.history(),[])
 def refund_return(self):
  self.d.monitor.adjustment('A','TEST-LINE','2026-02-01','test','8','1','0.50');self.d.corrections.returned('EV','TEST-LINE','RETURN-1','2026-02-02','test','CONFIRM_POSSESSION_FULL_REFUND')
 def test_correct_after_return(self):
  self.d.dispatch.mark_sent('TEST-LINE','2026-01-04',True);self.refund_return();self.assertRaises(ValueError,self.d.dispatch.correct,'C','TEST-LINE','','test',True);self.assertRaises(ValueError,self.d.dispatch.correct,'C','TEST-LINE','2026-02-03','test',True)
 def test_lot_profit(self):
  r=lot_results.rows(self.d.catalog.db)[0];self.assertEqual((r['active'],r['realized_profit_eur'],r['cash_recovery_eur'],r['allocation_gap_eur']),(3,'3.50','-5.50','0.00'))
 def test_lot_return(self):
  self.refund_return();r=lot_results.rows(self.d.catalog.db)[0];self.assertEqual((r['active'],r['realized_profit_eur'],r['remaining_cost_eur'],r['allocation_gap_eur']),(4,'-1.00','12.00','0.00'))
 def test_ledger_reconciliation(self):
  self.refund_return();db=self.d.catalog.db
  for start,end in [('2026-01-01','2026-01-31'),('2026-02-01','2026-02-28'),('2026-01-01','2026-02-28')]:
   rows=list(csv.DictReader(io.StringIO(ledger_export.export(db,start,end,True).decode('utf-8-sig')),delimiter=';'));r=period_report.report(db,start,end);self.assertEqual(sum(Decimal(x['result_eur']) for x in rows),Decimal(r['result_eur']));self.assertEqual(-sum(Decimal(x['purchase_separate_eur']) for x in rows),Decimal(r['purchases_eur']));self.assertTrue(all(x['mode']=='TRIAL' for x in rows))
 def test_csv_formula(self):
  for s in ['=A1','+1','-1','@x','  =A1','\tfoo']:self.assertTrue(ledger_export.safe(s).startswith("'"))
  self.assertEqual(ledger_export.safe('TEST-01'),'TEST-01')
 def test_stocktake(self):
  before=self.d.stock.all();r=stocktake.compare(self.d.locations,'test-a1','TEST-01\nTEST-01\nTEST-04\nTEST-03\nUNKNOWN');self.assertEqual(r['matched'],['TEST-01']);self.assertEqual(r['missing'],['TEST-02']);self.assertEqual(r['duplicates'],{'TEST-01':2});self.assertEqual(r['unknown_or_sold'],['TEST-03','UNKNOWN']);self.assertEqual(r['other_location'],[{'sku':'TEST-04','location':''}]);self.assertEqual(before,self.d.stock.all())
 def test_stocktake_empty(self):
  self.assertEqual(stocktake.compare(self.d.locations,'TEST-A1','')['missing'],['TEST-01','TEST-02']);self.assertRaises(ValueError,stocktake.compare,self.d.locations,'','')
 def test_audit_package_and_correction(self):
  self.second();self.d.dispatch.mark_package('P1',['TEST-LINE','LINE2'],'2026-01-05',True);self.d.dispatch.correct('C','LINE2','2026-01-06','test',True);db=self.d.catalog.db;self.assertTrue(inspect(db,self.d.photos)['ok']);db.execute("UPDATE dispatch_packages SET sent_on='2026-01-01'");db.execute("UPDATE dispatch_corrections SET new_date='2026-01-01'");codes={r['code'] for r in inspect(db,self.d.photos)['errors']};self.assertTrue({'PACKAGE_DATE','DISPATCH_CORRECTION'}<=codes)
 def test_restore_new_schema(self):
  self.second();self.d.dispatch.mark_package('P1',['TEST-LINE','LINE2'],'2026-01-05',True);self.d.dispatch.correct('C','LINE2','2026-01-06','test',True);a=gui_backup.create(self.root,True);out=gui_backup.restore_local(self.root,Path(a['file']).name,a['sha256'],True);p=Path(out['restored_to']);d=Data(p/'catalog.sqlite3',p/'photos');self.addCleanup(d.close);self.assertEqual(len(d.dispatch.packages()),2);self.assertEqual(len(d.dispatch.history()),1)
 def test_http(self):
  self.second()
  with LocalServer(self.root/'catalog.sqlite3',self.root/'photos',trial=True) as server:
   t=threading.Thread(target=server.serve_forever);t.start();o=build_opener(ProxyHandler({}))
   try:
    def get(path):
     with o.open(server.url+path,timeout=5) as r:return r.read().decode('utf-8-sig')
    token=re.search(r'name="csrf" value="([^"]+)"',get('/dispatch')).group(1)
    def post(path,fields):
     raw=urlencode({'csrf':token,**fields},doseq=True).encode()
     with o.open(Request(server.url+path,data=raw,headers={'Origin':server.url}),timeout=5) as r:return r.read().decode()
    self.assertIn('Zapisano wspólną paczkę',post('/dispatch-package',{'package_id':'P','lines':['TEST-LINE','LINE2'],'sent_on':'2026-01-05','confirmed':'yes'}));self.assertIn('Zapisano korektę',post('/dispatch-correct',{'event_id':'C','line_id':'LINE2','new_date':'','reason':'test','confirmed':'yes'}));self.assertIn('Porównanie bez zmiany',post('/stocktake',{'location':'TEST-A1','scans':'TEST-01','confirmed':'yes'}));self.assertIn('Rzeczywiste wyniki kolekcji',get('/lots-result'));self.assertIn('result_eur',get('/ledger.csv?start=2026-01-01&end=2026-01-31'))
    for path in NAV:self.assertIn('TRYB PRÓBNY',get(path))
   finally:server.shutdown();t.join()
