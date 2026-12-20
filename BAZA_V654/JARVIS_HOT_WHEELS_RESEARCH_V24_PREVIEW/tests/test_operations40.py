import tempfile,unittest,threading,re
from pathlib import Path
from urllib.request import build_opener,ProxyHandler,Request
from urllib.parse import urlencode
from urllib.error import HTTPError
from app import trial, research_queue, print_labels, period_report, gui_backup
from app.ui import Data,LocalServer,NAV
from app.comps import Comp
from app.audit import inspect

class Operations40(unittest.TestCase):
 def setUp(self):
  self.t=tempfile.TemporaryDirectory();self.root=Path(self.t.name)/'data';self.root.mkdir();trial.seed(self.root);self.d=Data(self.root/'catalog.sqlite3',self.root/'photos',True)
 def tearDown(self):self.d.close();self.t.cleanup()
 def test_research_group_and_missing(self):
  rows=research_queue.rows(self.d.stock,self.d.comps,'2026-01-03');self.assertEqual(len(rows),1);r=rows[0];self.assertEqual(r['skus'],['TEST-01','TEST-02']);self.assertEqual(r['sold'],0);self.assertIsNone(r['median_sold']);self.assertIn('LH_Sold=1',r['sold_url']);self.assertIn('TEST',r['query'])
 def test_research_separates_sources_and_dates(self):
  c=self.d.catalog.get('TEST-01'); key=c.match_key(); rows=[Comp('A','TEST-01',key,'active','9','0','EUR','2026-01-03','https://www.ebay.de/itm/TEST1','synthetic','test'),Comp('B','TEST-02',key,'sold','4','0','EUR','2026-01-03','https://www.ebay.de/itm/TEST2','synthetic','test')];self.d.comps.add_many(rows)
  r=research_queue.rows(self.d.stock,self.d.comps,'2026-01-03',90,True)[0];self.assertEqual(r['sold'],1);self.assertEqual(str(r['median_sold']),'4.00');self.assertEqual(r['active'],1);self.assertEqual(research_queue.rows(self.d.stock,self.d.comps,'2026-01-03')[0]['sold'],0);self.assertEqual(research_queue.rows(self.d.stock,self.d.comps,'2026-07-03',90,True)[0]['sold'],0)
 def test_research_invalid_range(self):
  with self.assertRaises(ValueError):research_queue.rows(self.d.stock,self.d.comps,'2026-01-03',0)
 def test_labels_only_selected_order(self):
  s=print_labels.render(self.d.locations,['TEST-02','TEST-04']);self.assertLess(s.index('TEST-02'),s.index('TEST-04'));self.assertNotIn('TEST-01',s);self.assertIn('Bez miejsca',s);self.assertIn('TEST-A1',s)
 def test_labels_reject_sold_duplicate_empty(self):
  for skus in [[],['TEST-03'],['TEST-01','TEST-01'],['missing']]:
   with self.assertRaises(ValueError):print_labels.render(self.d.locations,skus)
 def test_labels_escape(self):
  class L:
   def rows(self):return [{'sku':'<x>','name':'<script>','location':'','lot_id':'<z>'}]
  s=print_labels.render(L(),['<x>']);self.assertNotIn('<script>',s);self.assertIn('&lt;script&gt;',s)
 def test_dispatch_sent_and_location(self):
  r=self.d.dispatch.rows()[0];self.assertEqual(r['status'],'pending');self.assertEqual(r['location'],'TEST-A1');self.d.dispatch.mark_sent('TEST-LINE','2026-01-04',True);self.assertEqual(self.d.dispatch.rows()[0]['status'],'sent');self.assertTrue(inspect(self.d.catalog.db,self.d.photos)['ok'])
  with self.assertRaises(ValueError):self.d.dispatch.mark_sent('TEST-LINE','2026-01-05',True)
 def test_dispatch_confirmation_and_date(self):
  for day,ok in [('2026-01-02',True),('2026-01-04',False)]:
   with self.assertRaises(ValueError):self.d.dispatch.mark_sent('TEST-LINE',day,ok)
  self.assertEqual(self.d.dispatch.rows()[0]['status'],'pending')
 def refund(self):self.d.monitor.adjustment('ADJ','TEST-LINE','2026-02-01','synthetic','8','1','0.50')
 def test_dispatch_full_refund_holds(self):
  self.refund();self.assertEqual(self.d.dispatch.rows()[0]['status'],'hold');self.assertRaises(ValueError,self.d.dispatch.mark_sent,'TEST-LINE','2026-02-02',True)
 def test_dispatch_return_keeps_sent_date(self):
  self.d.dispatch.mark_sent('TEST-LINE','2026-01-04',True);self.refund();self.d.corrections.returned('EV','TEST-LINE','RETURN-1','2026-02-02','test','CONFIRM_POSSESSION_FULL_REFUND');r=self.d.dispatch.rows()[0];self.assertEqual(r['status'],'returned');self.assertEqual(r['sent_on'],'2026-01-04')
 def test_period_reconciles_across_months(self):
  self.refund();self.d.corrections.returned('EV','TEST-LINE','RETURN-1','2026-02-02','test','CONFIRM_POSSESSION_FULL_REFUND');db=self.d.catalog.db
  jan=period_report.report(db,'2026-01-01','2026-01-31');feb=period_report.report(db,'2026-02-01','2026-02-28');whole=period_report.report(db,'2026-01-01','2026-02-28');self.assertEqual(jan['result_eur'],'3.50');self.assertEqual(jan['purchases_eur'],'12.00');self.assertEqual(feb['result_eur'],'-4.50');self.assertEqual(feb['returned_cost_eur'],'3.00');self.assertEqual(whole['result_eur'],self.d.monitor.report('2026-02-28')['recorded_profit_before_tax_eur']);self.assertEqual(whole['result_eur'],'-1.00')
 def test_period_invalid_and_empty(self):
  self.assertRaises(ValueError,period_report.report,self.d.catalog.db,'2026-02-01','2026-01-01');r=period_report.report(self.d.catalog.db,'2026-03-01','2026-03-31');self.assertEqual(r['sales_count'],0);self.assertEqual(r['result_eur'],'0.00')
 def test_restore_with_dispatch_and_isolation(self):
  self.d.dispatch.mark_sent('TEST-LINE','2026-01-04',True);a=gui_backup.create(self.root,True);name=Path(a['file']).name;self.assertEqual(gui_backup.list_local(self.root),[name]);out=gui_backup.restore_local(self.root,name,a['sha256'],True);self.assertFalse(out['activated']);p=Path(out['restored_to']);self.assertEqual(p.parent,self.root/'restored');self.assertTrue(out['original_untouched']);d=Data(p/'catalog.sqlite3',p/'photos');self.addCleanup(d.close);self.assertEqual(d.dispatch.rows()[0]['status'],'sent');self.assertEqual(self.d.dispatch.rows()[0]['status'],'sent');self.assertTrue(out['audit']['ok'])
 def test_restore_refusals(self):
  a=gui_backup.create(self.root,True);name=Path(a['file']).name
  for n,h,c in [(name,'0'*64,True),(name,a['sha256'],False),('../'+name,a['sha256'],True)]:
   with self.assertRaises(ValueError):gui_backup.restore_local(self.root,n,h,c)
  self.assertEqual(list((self.root/'restored').iterdir()),[]);self.assertEqual(len(self.d.catalog.all()),4)
 def test_restore_symlinks(self):
  a=gui_backup.create(self.root,True);name=Path(a['file']).name;other=Path(self.t.name)/'outside';other.mkdir();(self.root/'restored').symlink_to(other,target_is_directory=True);self.assertRaises(ValueError,gui_backup.restore_local,self.root,name,a['sha256'],True);self.assertEqual(list(other.iterdir()),[])
 def test_http_new_routes_and_actions(self):
  with LocalServer(self.root/'catalog.sqlite3',self.root/'photos',trial=True) as server:
   thread=threading.Thread(target=server.serve_forever);thread.start();o=build_opener(ProxyHandler({}))
   try:
    def get(path):
     with o.open(server.url+path,timeout=5) as r:return r.read().decode()
    page=get('/labels');token=re.search(r'name="csrf" value="([^"]+)"',page).group(1)
    def post(path,fields):
     raw=urlencode({'csrf':token,**fields},doseq=True).encode()
     with o.open(Request(server.url+path,data=raw,headers={'Origin':server.url}),timeout=5) as r:return r.read().decode()
    self.assertIn('Kolejka sprawdzania cen',get('/research'));self.assertIn('class="stocklabel"',post('/print-labels',{'skus':['TEST-01']}));self.assertIn('Zapisano faktyczną wysyłkę',post('/dispatch-sent',{'line_id':'TEST-LINE','sent_on':'2026-01-04','confirmed':'yes'}));self.assertIn('3.50',get('/period?start=2026-01-01&end=2026-01-31'));self.assertIn('archive_verified',post('/local-backup',{'confirmed':'yes'}));name=gui_backup.list_local(self.root)[0];from hashlib import sha256;digest=sha256((self.root/'backups'/name).read_bytes()).hexdigest();self.assertIn('Odtworzono do osobnego katalogu',post('/restore-local',{'backup':name,'sha256':digest,'confirmed':'yes'}));self.assertEqual(len(list((self.root/'restored').iterdir())),1)
    for path in NAV:self.assertIn('TRYB PRÓBNY',get(path))
   finally:server.shutdown();thread.join()
