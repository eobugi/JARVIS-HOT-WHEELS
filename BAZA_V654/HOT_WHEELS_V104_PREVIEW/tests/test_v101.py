import json, shutil, unittest
from pathlib import Path
from unittest.mock import patch
from test_v96 import RevisionFixture
from jarvis_hw import recovery_v97 as recover,lineage_v98 as lineage,operator_v99 as operator,restore_audit_v100 as audit,rehearsal_v101 as rehearsal,source_registry_v94 as registry,portable_sources_v92 as portable,event_commit_v93 as commit,portfolio_sources_v87 as src
from jarvis_hw.workflow import digest
from jarvis_hw.transfer import encoded

class RecoveryFixture(RevisionFixture):
 def setup_reg(self):
    s=self.specs();p=self.a.root/'reg.json';r=registry.create(s,p,confirmed=True);return s,p,digest(encoded(r))
 def intent(self):
    s,p,h=self.setup_reg();d,_,token=self.proposal(s);r=self.a.root/'rev';o=self.a.root/'next.json';i=self.a.root/'intent.json';sha=recover.prepare(p,d,token,r,o,i,parent_sha256=h,confirmation=recover.CONFIRM);return s,p,h,d,token,r,o,i,sha
 def captures(self,s):
    out=[]
    for i,x in enumerate(s):
        pkg=self.b.root/f'pkg{i}';rest=self.b.root/f'rest{i}';r=portable.capture(x,pkg,confirmed=True);portable.restore(pkg,rest,expected_sha256=r['package_sha256'],confirmed=True);out.append(dict(collection=x['id'],package=str(pkg),restored=str(rest),package_sha256=r['package_sha256']))
    return out

class V97(RecoveryFixture):
 def test_prepare_wrong_preview(self):
    s,p,h=self.setup_reg();d,_,token=self.proposal(s);r=self.a.root/'rev';o=self.a.root/'next.json';i=self.a.root/'intent.json'
    with self.assertRaises(ValueError):recover.prepare(p,d,'0'*64,r,o,i,parent_sha256=h,confirmation=recover.CONFIRM)
    self.assertFalse(i.exists())
 def test_fresh_and_idempotent(self):
    s,p,h,d,t,r,o,i,sha=self.intent();a=recover.resume(i,intent_sha256=sha,confirmation=recover.CONFIRM);self.assertEqual(a,recover.resume(i,intent_sha256=sha,confirmation=recover.CONFIRM));self.assertEqual(registry.verify_chain([p,o]),a['registry']);self.assertEqual(digest(encoded(registry.verify(p))),h)
 def test_orphan_recovered_without_recommit(self):
    s,p,h,d,t,r,o,i,sha=self.intent();self.save(s,d,t,r)
    with patch.object(commit,'commit',side_effect=AssertionError('must not replay write')):a=recover.resume(i,intent_sha256=sha,confirmation=recover.CONFIRM)
    self.assertEqual(a['registry']['revision'],2)
 def test_partial_orphan_blocks(self):
    *_,r,o,i,sha=self.intent();r.mkdir()
    with self.assertRaises((ValueError,FileNotFoundError)):recover.resume(i,intent_sha256=sha,confirmation=recover.CONFIRM)
    self.assertFalse(o.exists())
 def test_wrong_anchor_or_no_consent(self):
    *_,r,o,i,sha=self.intent()
    for h,c in [(sha,None),('0'*64,recover.CONFIRM)]:
        with self.assertRaises(ValueError):recover.resume(i,intent_sha256=h,confirmation=c)
    self.assertFalse(r.exists())
 def test_interrupted_publish(self):
    *_,r,o,i,sha=self.intent()
    with patch.object(recover,'_atomic_new',side_effect=OSError('simulated publish failure')):
        with self.assertRaises(OSError):recover.resume(i,intent_sha256=sha,confirmation=recover.CONFIRM)
    self.assertTrue(r.exists());self.assertFalse(o.exists());self.assertEqual(recover.resume(i,intent_sha256=sha,confirmation=recover.CONFIRM)['registry']['revision'],2)
 def test_existing_unrelated_registry_blocks(self):
    *_,r,o,i,sha=self.intent();o.write_text('{}')
    with self.assertRaises(ValueError):recover.resume(i,intent_sha256=sha,confirmation=recover.CONFIRM)
    self.assertEqual(o.read_text(),'{}')

class V98(RecoveryFixture):
 def test_history_after_paths_removed(self):
    self.a.sent();self.a.adjust();self.a.returned();self.a.review_return('RETURN1');s,p,h=self.setup_reg();e=self.captures(s[:1])[0]
    for k in ('receipt','batch','operations'):shutil.rmtree(s[0][k])
    for x in self.a.root.glob('*.png'):x.unlink()
    a=lineage.audit(p,e['collection'],e['package'],e['restored'],parent_sha256=h,package_sha256=e['package_sha256']);self.assertTrue(a['history_preserved']);self.assertFalse(a['activated'])
 def test_missing_package_anchor(self):
    s,p,h=self.setup_reg();e=self.captures(s[:1])[0]
    with self.assertRaises(ValueError):lineage.audit(p,e['collection'],e['package'],e['restored'],parent_sha256=h,package_sha256=None)
 def test_wrong_parent(self):
    s,p,h=self.setup_reg();e=self.captures(s[:1])[0]
    with self.assertRaises(ValueError):lineage.audit(p,e['collection'],e['package'],e['restored'],parent_sha256='0'*64,package_sha256=e['package_sha256'])
 def test_wrong_collection(self):
    s,p,h=self.setup_reg();e=self.captures(s[:1])[0]
    with self.assertRaises(ValueError):lineage.audit(p,'B',e['package'],e['restored'],parent_sha256=h,package_sha256=e['package_sha256'])
 def test_wrong_restore_proof(self):
    s,p,h=self.setup_reg();e=self.captures(s[:1])[0];path=Path(e['restored'])/'restore.json';v=json.loads(path.read_text());v['original_ledger_sha256']='0'*64;path.write_text(json.dumps(v))
    with self.assertRaises(ValueError):lineage.audit(p,'A',e['package'],e['restored'],parent_sha256=h,package_sha256=e['package_sha256'])

class V99(RecoveryFixture):
 def test_location_draft(self):
    s=self.specs();before=src.binding(src.load(s));p=operator.build(s);c=next(c for c in p['cards'] if c['can_prepare_location']);r=operator.prepare_location(s,c['token'],location='A 01',event_id='S1',evidence='Checked shelf');self.assertFalse(r['applied']);self.assertFalse(r['draft']['event']['confirmed']);self.assertEqual(src.binding(src.load(s)),before);self.assertEqual(commit.preview_token(s,r['draft'])[1],r['preview_sha256']);self.assertIn(c['token'],operator.render(p))
 def test_stale_token(self):
    s=self.specs();p=operator.build(s);c=next(c for c in p['cards'] if c['can_prepare_location']);d,_,h=self.proposal(s);new=self.save(s,d,h)['specs']
    with self.assertRaises(ValueError):operator.prepare_location(new,c['token'],location='A 01',event_id='S2',evidence='Checked shelf')
 def test_incomplete_blocks(self):
    s=self.specs();s[1]['receipt']=str(self.b.root/'missing');p=operator.build(s);self.assertFalse(p['complete']);self.assertFalse(any(c['can_prepare_location'] for c in p['cards']))
 def test_other_task_not_actionable(self):
    s=self.specs();p=operator.build(s);c=next(c for c in p['cards'] if not c['can_prepare_location']);
    with self.assertRaises(ValueError):operator.prepare_location(s,c['token'],location='A 01',event_id='S1',evidence='Checked shelf')

class V100(RecoveryFixture):
 def test_full_coverage(self):
    self.a.sent();self.a.adjust();self.a.returned();s,p,h=self.setup_reg();a=audit.audit(p,self.captures(s),parent_sha256=h);self.assertTrue(a['complete']);self.assertEqual(len(a['specs']),2);self.assertFalse(a['activated'])
 def test_missing_and_duplicate(self):
    s,p,h=self.setup_reg();e=self.captures(s[:1]);
    for items in (e,e*2):
        with self.assertRaises(ValueError):audit.audit(p,items,parent_sha256=h)
 def test_photo_tamper(self):
    s,p,h=self.setup_reg();e=self.captures(s);next((Path(e[0]['package'])/'photos').iterdir()).write_bytes(b'changed')
    with self.assertRaises(ValueError):audit.audit(p,e,parent_sha256=h)

class V101(RecoveryFixture):
 def test_end_to_end(self):
    self.a.sent();self.a.adjust();self.a.returned();s,p,h=self.setup_reg();out=self.a.root/'rehearsal';r=rehearsal.run(p,out,parent_sha256=h,confirmation='CONFIRM_LOCAL_REHEARSAL');self.assertTrue(r['audit']['complete']);self.assertTrue(r['panel']['complete']);self.assertFalse(r['activated']);self.assertEqual(digest(encoded(registry.verify(p))),h);self.assertTrue((out/'tasks.html').is_file());self.assertEqual(json.loads((out/'report.json').read_text()),r)
 def test_confirmation_and_anchor(self):
    s,p,h=self.setup_reg();out=self.a.root/'rehearsal'
    for a,c in ((h,None),('0'*64,'CONFIRM_LOCAL_REHEARSAL')):
        with self.assertRaises(ValueError):rehearsal.run(p,out,parent_sha256=a,confirmation=c)
    self.assertFalse(out.exists())
 def test_existing_folder(self):
    s,p,h=self.setup_reg();out=self.a.root/'rehearsal';out.mkdir()
    with self.assertRaises(FileExistsError):rehearsal.run(p,out,parent_sha256=h,confirmation='CONFIRM_LOCAL_REHEARSAL')
