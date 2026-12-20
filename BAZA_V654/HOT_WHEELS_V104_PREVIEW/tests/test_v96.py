import copy,json,shutil,unittest,io
from contextlib import redirect_stdout
from unittest.mock import patch
from pathlib import Path
from test_v91 import PortfolioFixture
from test_v86 import Fixture86
from jarvis_hw import portable_sources_v92 as portable,event_commit_v93 as commit,source_registry_v94 as registry,operational_tasks_v95 as tasks,local_workbench_v96 as work,portfolio_sources_v87 as src,portfolio_event_v90 as event,operations_v86 as ops,portfolio_v91 as panel
from jarvis_hw.workflow import digest
from jarvis_hw.transfer import encoded

class V92(PortfolioFixture):
 def test_transfer_after_original_paths_gone(self):
    self.a.sent();self.a.adjust();self.a.returned();self.a.review_return('RETURN1');s=self.specs()[0];old=ops.verify_export(s['receipt'],s['batch'],s['operations']);pkg=self.b.root/'capture';r=portable.capture(s,pkg,confirmed=True); moved=self.b.root/'moved';pkg.rename(moved)
    for key in ('receipt','batch','operations'):shutil.rmtree(s[key])
    for p in self.a.root.glob('*.png'):p.unlink()
    new=portable.restore(moved,self.b.root/'restored',expected_sha256=r['package_sha256'],confirmed=True)
    ledger,report=ops.verify_export(new['receipt'],new['batch'],new['operations']);self.assertEqual(report['recorded_profit_before_tax_eur'],'2.50');self.assertEqual(report['remaining_inventory_cost_eur'],'4.51');self.assertEqual(report['relist_reviews'][0]['draft']['price_eur'],'11.00');self.assertNotEqual(ledger['base_sha256'],old[0]['base_sha256']);self.assertEqual(json.loads((moved/'operations/ledger.json').read_text()),old[0])
 def test_bad_anchor_and_photo_tamper(self):
    s=self.specs()[0];pkg=self.b.root/'capture';r=portable.capture(s,pkg,confirmed=True)
    with self.assertRaises(ValueError):portable.restore(pkg,self.b.root/'bad',expected_sha256='0'*64,confirmed=True)
    p=next((pkg/'photos').iterdir());p.write_bytes(b'changed')
    with self.assertRaises(ValueError):portable.inspect(pkg,expected_sha256=r['package_sha256'])
 def test_no_consent_and_no_overwrite(self):
    s=self.specs()[0];pkg=self.b.root/'capture'
    with self.assertRaises(ValueError):portable.capture(s,pkg)
    r=portable.capture(s,pkg,confirmed=True)
    with self.assertRaises(FileExistsError):portable.capture(s,pkg,confirmed=True)
    with self.assertRaises(ValueError):portable.restore(pkg,self.b.root/'restored',expected_sha256=r['package_sha256'])
 def test_missing_original_photo_blocks_capture(self):
    s=self.specs()[0];Path(self.a.d['rows'][0]['photos'][0]).unlink()
    with self.assertRaises(ValueError):portable.capture(s,self.b.root/'capture',confirmed=True)
 def test_capture_budget(self):
    s=self.specs()[0];out=self.b.root/'capture'
    with patch.object(portable,'MAX_PHOTO_BYTES',1),self.assertRaises(ValueError):portable.capture(s,out,confirmed=True)
    self.assertFalse(out.exists())
 def test_symlink_package(self):
    s=self.specs()[0];pkg=self.b.root/'capture';r=portable.capture(s,pkg,confirmed=True);link=self.b.root/'link';link.symlink_to(pkg,target_is_directory=True)
    with self.assertRaises(ValueError):portable.restore(link,self.b.root/'restored',expected_sha256=r['package_sha256'],confirmed=True)
 def test_manifest_extra_file(self):
    s=self.specs()[0];pkg=self.b.root/'capture';r=portable.capture(s,pkg,confirmed=True);(pkg/'extra').write_text('unexpected')
    with self.assertRaises(ValueError):portable.inspect(pkg,expected_sha256=r['package_sha256'])

class RevisionFixture(PortfolioFixture):
 def move(self,sku=None):return dict(self.a.e('storage',event_id='S1',skus=[sku or self.a.skus[0]],location='A 01'),on='2026-12-15',confirmed=False)
 def proposal(self,s):
    d=event.prepare(s,'A',self.move());p,h=commit.preview_token(s,d);return d,p,h
 def save(self,s,d,h,dest=None):return commit.commit(s,d,dest or self.a.root/'revision',expected_preview_sha256=h,confirmation='CONFIRM_NEW_LOCAL_REVISION')

class V93(RevisionFixture):
 def test_commit_append_only(self):
    s=self.specs();old=src.load(s);d,p,h=self.proposal(s);r=self.save(s,d,h);self.assertEqual(r['report'],p['report']);self.assertEqual(src.load(s),old);self.assertEqual(src.load(r['specs'])[0]['ledger']['events'][-1]['confirmed'],True);self.assertEqual(r['report']['storage']['active'][0]['location'],'A 01')
 def test_wrong_token_and_no_confirmation(self):
    s=self.specs();d,p,h=self.proposal(s);out=self.a.root/'revision'
    with self.assertRaises(ValueError):commit.commit(s,d,out,expected_preview_sha256=h)
    with self.assertRaises(ValueError):self.save(s,d,'0'*64)
    self.assertFalse(out.exists())
 def test_edited_draft_rejected(self):
    s=self.specs();d,p,h=self.proposal(s);d['event']['location']='A 02'
    with self.assertRaises(ValueError):self.save(s,d,h)
 def test_inside_source_rejected(self):
    s=self.specs();d,p,h=self.proposal(s)
    with self.assertRaises(ValueError):self.save(s,d,h,Path(s[0]['operations'])/'new')
 def test_new_path_not_overwritten(self):
    s=self.specs();d,p,h=self.proposal(s);out=self.a.root/'revision';self.save(s,d,h,out)
    with self.assertRaises(FileExistsError):self.save(s,d,h,out)

class V94(RevisionFixture):
 def test_chain(self):
    s=self.specs();p=self.a.root/'reg1.json';q=self.a.root/'reg2.json';r=registry.create(s,p,confirmed=True);d,_,h=self.proposal(s);c=self.save(s,d,h);r2=registry.extend(p,c['specs'],q,expected_parent_sha256=digest(encoded(r)),confirmed=True);self.assertEqual(registry.verify_chain([p,q]),r2);self.assertEqual(r2['revision'],2);self.assertEqual(registry.verify(p),r)
 def test_missing_collection(self):
    s=self.specs();p=self.a.root/'reg.json';r=registry.create(s,p,confirmed=True)
    with self.assertRaises(ValueError):registry.extend(p,s[:1],self.a.root/'new.json',expected_parent_sha256=digest(encoded(r)),confirmed=True)
 def test_history_rewrite(self):
    self.a.location();s=self.specs();p=self.a.root/'reg.json';r=registry.create(s,p,confirmed=True);led=copy.deepcopy(self.a.ledger);led['events'][0]['location']='A 02';out=self.a.root/'changed';ops.export(self.a.inbox,self.a.b,led,out);n=copy.deepcopy(s);n[0]['operations']=str(out)
    with self.assertRaises(ValueError):registry.extend(p,n,self.a.root/'new.json',expected_parent_sha256=digest(encoded(r)),confirmed=True)
 def test_no_revision_and_wrong_parent(self):
    s=self.specs();p=self.a.root/'reg.json';r=registry.create(s,p,confirmed=True)
    for h in ('0'*64,digest(encoded(r))):
        with self.assertRaises(ValueError):registry.extend(p,s,self.a.root/'new.json',expected_parent_sha256=h,confirmed=True)
 def test_registry_tamper(self):
    s=self.specs();p=self.a.root/'reg.json';r=registry.create(s,p,confirmed=True);r['state']['portfolio_sha256']='0'*64;p.write_text(json.dumps(r))
    with self.assertRaises(ValueError):registry.verify(p)

class V95(PortfolioFixture):
 def test_complete_tasks(self):
    self.a.location();self.a.ordered();r=tasks.build(self.specs());self.assertTrue(r['complete']);self.assertEqual(r['task_counts']['pick_and_pack'],1);self.assertEqual(r['task_counts']['locate_pending_order'],1);self.assertEqual(r['finance']['recorded_profit_before_tax_eur'],'8.99')
 def test_missing_source_no_totals(self):
    s=self.specs();s[1]['receipt']=str(self.b.root/'missing');r=tasks.build(s);self.assertFalse(r['complete']);self.assertEqual(r['verified_count'],1);self.assertIsNone(r['finance']);self.assertIsNone(r['stock']);self.assertIsNone(r['portfolio_sha256']);self.assertTrue(r['tasks_provisional'])
 def test_invalid_source_no_totals(self):
    s=self.specs();(Path(s[1]['operations'])/'report.json').write_text('{}');r=tasks.build(s);self.assertFalse(r['complete']);self.assertEqual(r['issues'][0]['kind'],'invalid_source');self.assertIsNone(r['finance'])
 def test_collision_no_totals(self):
    self.a.ordered();self.b.ordered();r=tasks.build(self.specs());self.assertFalse(r['complete']);self.assertIsNone(r['finance']);self.assertEqual(r['issues'][0]['kind'],'inconsistent_sources')
 def test_hold_priority_and_export(self):
    self.a.ordered();self.a.adjust();r=tasks.export(self.specs(),self.a.root/'taskreport');self.assertEqual(r['tasks'][0]['kind'],'resolve_shipping_hold');self.assertIn('resolve_shipping_hold',(self.a.root/'taskreport/tasks.html').read_text());self.assertFalse(r['remote_actions'])

class V96(RevisionFixture):
 def test_full_lifecycle_and_revision(self):
    self.a.sent();self.a.adjust();self.a.returned();self.a.review_return('RETURN1');s=self.specs();p=self.a.root/'r1.json';reg=registry.create(s,p,confirmed=True);d=event.prepare(s,'A',self.move('RETURN1'));_,h=commit.preview_token(s,d);out=self.a.root/'revision';q=self.a.root/'r2.json';r=work.advance(s,d,h,out,p,q,expected_parent_sha256=digest(encoded(reg)),confirmation='CONFIRM_NEW_LOCAL_REVISION');self.assertEqual(registry.verify_chain([p,q]),r['registry']);self.assertEqual(r['tasks']['finance']['recorded_profit_before_tax_eur'],'2.50');self.assertEqual(r['tasks']['finance']['remaining_inventory_cost_eur'],'13.52');self.assertEqual(r['commit']['report']['storage']['active'][0]['location'],'A 01');self.assertFalse(r['remote_actions']);self.assertEqual(panel.build(r['registry']['state']['specs'])['finance'],r['tasks']['finance'])
 def test_registry_mismatch_blocks_commit(self):
    s=self.specs();p=self.a.root/'r1.json';reg=registry.create(s,p,confirmed=True);d,_,h=self.proposal(s)
    with self.assertRaises(ValueError):work.advance(s,d,h,self.a.root/'revision',p,self.a.root/'r2.json',expected_parent_sha256='0'*64,confirmation='CONFIRM_NEW_LOCAL_REVISION')
    self.assertFalse((self.a.root/'revision').exists())
 def test_cli_preview(self):
    s=self.specs();p=self.a.root/'spec.json';p.write_text(json.dumps(s));e=self.a.root/'event.json';e.write_text(json.dumps(self.move()));d=self.a.root/'draft.json';out=self.a.root/'preview.json'
    with redirect_stdout(io.StringIO()):
        work.main(['prepare',str(p),'--collection','A','--event',str(e),'--out',str(d)])
        with self.assertRaises(ValueError):work.main(['preview',str(p),'--draft',str(d),'--out',str(out)])
        r=work.main(['preview',str(p),'--draft',str(d),'--out',str(out),'--confirmed-local'])
    self.assertEqual(r,json.loads(out.read_text()));self.assertFalse(r['preview']['applied'])
