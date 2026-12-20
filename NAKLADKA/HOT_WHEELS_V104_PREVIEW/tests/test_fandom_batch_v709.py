import io,json,os,tempfile,unittest
from pathlib import Path
from urllib.parse import urlsplit,parse_qs
from PIL import Image
from jarvis_hw import fandom_batch_v709 as b

class Batch(unittest.TestCase):
    @classmethod
    def setUpClass(cls): cls.idx=b.load(os.environ['HW_FANDOM_INDEX'])
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.root=Path(t.name)
        self.raw=self.image('red')
    def image(self,color):
        f=io.BytesIO();Image.new('RGB',(64,40),color).save(f,format='PNG');return f.getvalue()
    def transport(self,url,limit,contact):
        q=parse_qs(urlsplit(url).query)
        if 'srsearch' in q:return json.dumps({'query':{'search':[{'title':'File:fixture.png'}]}}).encode()
        if 'titles' in q:
            info={'size':len(self.raw),'mime':'image/png','descriptionurl':'https://commons.wikimedia.org/wiki/File:fixture.png','url':'https://upload.wikimedia.org/wikipedia/commons/a/a0/fixture.png','extmetadata':{'LicenseUrl':{'value':'https://creativecommons.org/licenses/by/4.0/'},'Artist':{'value':'<script>fixture</script>'}}}
            return json.dumps({'query':{'pages':[{'title':q['titles'][0],'imageinfo':[info]}]}}).encode()
        return self.raw
    def runbatch(self,n=1):return b.run_batch(self.idx,self.root,n,'test contact',self.transport,0)
    def test_partition(self):
        groups=b.batches(self.idx);self.assertEqual(len(groups),369);self.assertEqual(sum(map(len,groups)),3682);self.assertEqual(len(set(sum(groups,[]))),3682)
    def test_priority(self):self.assertEqual(set(b.batches(self.idx)[0][:4]),{r['page_id'] for r in self.idx['rows'] if r['scope']=='eligible' and r['priority']})
    def test_invalid_batch(self):
        with self.assertRaises(ValueError):self.runbatch(370)
    def test_attempts(self):
        p,_=self.runbatch();before=(p/'batch.json').read_bytes();q,_=self.runbatch();self.assertNotEqual(p,q);self.assertEqual((p/'batch.json').read_bytes(),before)
    def test_inventory(self):
        self.runbatch();self.runbatch(2);r=b.collect(self.idx,self.root);self.assertEqual(len(r['rows']),1);self.assertEqual(len(r['rows'][0]['candidate_page_ids']),20);self.assertEqual(r['confirmed_models'],0);self.assertFalse(r['problems'])
    def test_tamper(self):
        p,_=self.runbatch();next(p.rglob('*.png')).write_bytes(b'wrong');r=b.collect(self.idx,self.root);self.assertFalse(r['rows']);self.assertTrue(r['problems'])
    def test_html(self):
        self.runbatch();h=b.review_html(self.idx,b.collect(self.idx,self.root),self.root);self.assertIn('&lt;script&gt;',h);self.assertNotIn('<script>',h)
    def test_offline(self):
        def fail(*args):raise OSError('offline fixture')
        _,r=b.run_batch(self.idx,self.root,1,'contact',fail,0);self.assertEqual(len(r['discovery_errors']),10);self.assertFalse(b.collect(self.idx,self.root)['rows'])
    def registry(self):
        page=b.batches(self.idx)[0][0];p=self.root/'ref.png';p.write_bytes(self.raw)
        r=b.bank.import_images(self.idx,[dict(page_id=page,file=p.name,image_source='fixture',author='fixture',rights_basis='fixture',rights_evidence='fixture')],self.root)
        return r
    def test_visual_review_gate(self):
        r=self.registry();self.assertFalse(b.shortlist(self.image('blue'),r,self.root)['suggestions'])
    def test_visual_reviewed(self):
        r=self.registry();r['rows'][0].update(model_reviewed=True,rights_reviewed=True);v=b.shortlist(self.image('blue'),r,self.root);self.assertEqual(len(v['suggestions']),1);self.assertFalse(v['model_confirmed']);self.assertFalse(v['suggestions'][0]['confirmed']);self.assertFalse(b.shortlist(self.raw,r,self.root)['suggestions'])
    def test_visual_changed(self):
        r=self.registry();r['rows'][0].update(model_reviewed=True,rights_reviewed=True);(self.root/'ref.png').write_bytes(self.image('green'))
        with self.assertRaises(ValueError):b.shortlist(self.image('blue'),r,self.root)
    def test_cross_batch_import(self):
        self.runbatch();self.runbatch(2);row=b.collect(self.idx,self.root)['rows'][0]
        d=dict(sha256=row['sha256'],page_id=row['candidate_page_ids'][0],reviewer='fixture',review_note='synthetic only',rights_reviewed=True,model_reviewed=True)
        out=self.root/'reviewed';r=b.review_import(self.idx,self.root,[d],out)
        self.assertEqual(len(r['rows']),1);self.assertFalse(r['rows'][0]['variant_reviewed']);self.assertTrue((out/'registry.json').exists())
        self.assertEqual(len(b.shortlist(self.image('blue'),r,out)['suggestions']),1)
    def test_cross_batch_requires_review(self):
        self.runbatch();row=b.collect(self.idx,self.root)['rows'][0];out=self.root/'reviewed'
        d=dict(sha256=row['sha256'],page_id=row['candidate_page_ids'][0],model_reviewed=True,rights_reviewed=False)
        with self.assertRaises(ValueError):b.review_import(self.idx,self.root,[d],out)
        self.assertFalse(out.exists())
