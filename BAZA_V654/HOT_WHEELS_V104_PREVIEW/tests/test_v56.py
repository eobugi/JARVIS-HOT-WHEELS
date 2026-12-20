import copy,json,tempfile,unittest
from pathlib import Path
from test_series import CAT
from test_v51 import fixture,response,reference
from jarvis_hw import vision_geometry_v52 as g, vision_capture_v53 as c,vision_merge_v54 as m,retry_compare_v55 as v,retry_session_v56 as s,crop_retry_v49 as crops,transfer
from jarvis_hw.workflow import digest

class V52(unittest.TestCase):
 def test_valid(self):self.assertEqual(g.normalize([0,.1,1,.9]),([0,.1,1,.9],'unchanged'))
 def test_clip(self):self.assertEqual(g.normalize([-.001,.1,1.001,.9]),([0,.1,1,.9],'clipped'))
 def test_bad_geometry(self):
    for b in ([.4,0,.3,1],[0,0,0,1],[0,False,1,1],[0,0,float('nan'),1],[0,1],None):self.assertIsNone(g.normalize(b)[0])
 def test_large_and_thin(self):
    for b in ([-.01,0,1,1],[-.004,0,.001,1],[-.004,0,-.001,1]):self.assertIsNone(g.normalize(b)[0])

class Setup(unittest.TestCase):
 def setUp(self):
    self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name);self.scan,self.blob=fixture(self.root/'scan');self.p=crops.render(self.scan,self.blob,self.root/'crops');self.swift=self.root/'fixture.swift';self.swift.write_text('// fixture');self.calls=[]
 def runner(self,paths):
    self.calls.append(paths);return transfer.encoded([dict(file=Path(p).name,lines=[dict(text='Honda Civic Type R',confidence=.9,box=[-.001,.2,.9,.8])],error=None) for p in paths])
 def capture(self):return c.collect(self.scan,self.root/'crops',self.swift,self.root/'journal',self.runner)
 def receipt(self):
    p,rows,j=self.capture();return m.make_receipt(self.scan,p,rows,j)

class V53(Setup):
 def test_resume_without_runner(self):
    first=self.capture();self.assertTrue(self.calls);self.calls.clear();self.assertEqual(first,self.capture());self.assertEqual(self.calls,[])
 def test_tamper(self):
    self.capture();(self.root/'journal'/'batch_0000.json').write_text('[]')
    with self.assertRaises(ValueError):self.capture()
 def test_input_change(self):
    self.capture();self.swift.write_text('other')
    with self.assertRaises(ValueError):self.capture()
 def test_malformed_retained(self):
    with self.assertRaises(json.JSONDecodeError):c.collect(self.scan,self.root/'crops',self.swift,self.root/'journal',lambda p:b'not json')
    self.assertEqual((self.root/'journal'/'batch_0000.json').read_bytes(),b'not json')
 def test_interrupt_resume_second_batch(self):
    from unittest.mock import patch
    calls=[]
    def interrupted(paths):
        calls.extend(paths)
        if len(calls)>1:raise RuntimeError('simulated interruption')
        return self.runner(paths)
    with patch.object(c,'BATCH',1):
        with self.assertRaises(RuntimeError):c.collect(self.scan,self.root/'crops',self.swift,self.root/'journal',interrupted)
        self.calls.clear();p,rows,j=self.capture();self.assertEqual(len(self.calls),1);self.assertEqual(len(rows),2);self.assertEqual(len(j['batches']),2)
 def test_batch_membership(self):
    with self.assertRaises(ValueError):c.parse(b'[{"file":"wrong"}]',['wanted'])

class V54(Setup):
 def test_quarantine_and_clip(self):
    rows=response(self.p);rows[0]['lines'] += [dict(text='bad',confidence=.9,box=[-.1,.1,.9,.8]),dict(text='clip',confidence=.9,box=[-.001,.2,.9,.8]),dict(text='',confidence=.9,box=[.1,.2,.9,.8])]; merged,stats=m.merge(self.scan,self.p,rows)
    self.assertEqual(stats['quarantined'],2);self.assertEqual(stats['clipped'],1);self.assertEqual(stats['total_lines'],stats['added']+stats['quarantined']);self.assertEqual(merged['observations'][0],self.scan['observations'][0]);self.assertEqual(len(stats['audit']),3)
 def test_receipt_replay(self):
    r=self.receipt();merged,stats=m.verify_receipt(self.scan,self.p,r);self.assertEqual(stats['clipped'],len(self.p['files']));self.assertFalse(r['native_execution_claim']);self.assertFalse(stats['pricing_approved']);self.assertEqual(digest(transfer.encoded(merged)),r['merged_scan_sha256'])
 def test_receipt_tamper(self):
    r=self.receipt();r['stats']['clipped']=0
    with self.assertRaises(ValueError):m.verify_receipt(self.scan,self.p,r)
 def test_results_not_bound_to_journal(self):
    p,rows,j=self.capture();rows[0]['lines'][0]['text']='Different';r=m.make_receipt(self.scan,p,rows,j)
    with self.assertRaises(ValueError):m.verify_receipt(self.scan,p,r)
 def test_incomplete(self):
    with self.assertRaises(ValueError):m.merge(self.scan,self.p,response(self.p)[:-1])
 def test_file_error(self):
    rows=response(self.p);rows[0].update(error='fixture',lines=[]);_,stats=m.merge(self.scan,self.p,rows);self.assertEqual(len(stats['errors']),1)

class V55(Setup):
 def test_comparison(self):
    transfer.write_new(self.root/'receipt.json',self.receipt());transfer.write_new(self.root/'ref.json',reference(self.scan,'synthetic'));r=v.execute(self.root/'scan',self.root/'crops',self.root/'receipt.json',CAT,self.root/'out',self.root/'ref.json');self.assertIn('changes',r);self.assertFalse(r['quality']['automatic_promotion']);self.assertFalse(r['native_execution_claim']);self.assertTrue((self.root/'out'/'review.html').exists())
 def test_no_reference_no_claim(self):
    transfer.write_new(self.root/'receipt.json',self.receipt());r=v.execute(self.root/'scan',self.root/'crops',self.root/'receipt.json',CAT,self.root/'out');self.assertNotIn('changes',r);self.assertNotIn('top1_improved',r['quality'])
 def test_quarantine_partial(self):
    p,rows,j=self.capture();rows[0]['lines'][0]['box']=[-1,0,1,1];j['batches'][0]['semantic_sha256']=digest(transfer.encoded(rows));transfer.write_new(self.root/'receipt.json',m.make_receipt(self.scan,p,rows,j));r=v.execute(self.root/'scan',self.root/'crops',self.root/'receipt.json',CAT,self.root/'out');self.assertTrue(r['quality']['partial'])
 def test_reject_tamper(self):
    r=self.receipt();r['merged_scan_sha256']='0'*64;transfer.write_new(self.root/'receipt.json',r)
    with self.assertRaises(ValueError):v.execute(self.root/'scan',self.root/'crops',self.root/'receipt.json',CAT,self.root/'out')

class V56(Setup):
 def run_session(self,**kw):return s.run(self.root/'scan',CAT,self.swift,self.root/'session',existing_crops=self.root/'crops',fixture_runner=self.runner,**kw)
 def test_end_to_end_and_resume(self):
    a=self.run_session();self.calls.clear();b=self.run_session();self.assertEqual(a,b);self.assertEqual(self.calls,[]);self.assertFalse(b['native_execution_claim'])
 def test_changed_input(self):
    self.run_session();self.swift.write_text('changed')
    with self.assertRaises(ValueError):self.run_session()
 def test_corrupt_output(self):
    self.run_session();(self.root/'session'/'comparison'/'before.json').write_text('{}')
    with self.assertRaises(ValueError):self.run_session()
 def test_preexisting_crops_unchanged(self):
    old=(self.root/'crops'/'plan.json').read_bytes();self.run_session();self.assertEqual(old,(self.root/'crops'/'plan.json').read_bytes())
