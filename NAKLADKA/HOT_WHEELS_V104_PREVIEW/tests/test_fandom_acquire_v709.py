import io,json,tempfile,unittest,os
from pathlib import Path
from PIL import Image
from jarvis_hw import fandom_acquire_v709 as a

class Acquisition(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.idx=json.loads(Path(os.environ['HW_FANDOM_INDEX']).read_text())
        cls.plan=a.seed_plan(cls.idx)
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.out=Path(self.tmp.name)/'out'
        b=io.BytesIO();Image.new('RGB',(64,40),'red').save(b,format='PNG');self.raw=b.getvalue()
        self.info={'size':len(self.raw),'mime':'image/png','descriptionurl':'https://commons.wikimedia.org/wiki/File:fixture.png','url':'https://upload.wikimedia.org/wikipedia/commons/a/a0/fixture.png','extmetadata':{'LicenseUrl':{'value':'https://creativecommons.org/licenses/by/4.0/'},'Artist':{'value':'Fixture author'}}}
    def transport(self,url,limit,contact):
        if url.startswith(a.API):
            from urllib.parse import urlsplit,parse_qs
            title=parse_qs(urlsplit(url).query)['titles'][0]
            return json.dumps({'query':{'pages':[{'title':title,'imageinfo':[self.info]}]}}).encode()
        return self.raw
    def acquire(self,plan=None): return a.acquire(self.idx,plan or self.plan[:1],self.out,'test contact',self.transport)
    def decision(self,row): return dict(sha256=row['sha256'],page_id=row['candidate_page_ids'][0],rights_reviewed=True,model_reviewed=True,reviewer='test operator',review_note='synthetic only')
    def test_queue(self): self.assertEqual(len(a.queue(self.idx)),3682)
    def test_seeds(self): self.assertEqual(len(self.plan),3); self.assertEqual([len(x['candidate_page_ids']) for x in self.plan],[4,1,2])
    def test_acquire_review_pending(self):
        row=self.acquire()['rows'][0];self.assertEqual(row['state'],'pending_review');self.assertFalse(row['rights_reviewed']);self.assertEqual((self.out/row['file']).read_bytes(),self.raw)
    def test_bad_license(self):
        self.info['extmetadata']['LicenseUrl']['value']='https://example.com';self.assertEqual(self.acquire()['rows'][0]['state'],'blocked');self.assertEqual(list(self.out.glob('*.png')),[])
    def test_length(self):
        self.info['size']+=1;self.assertEqual(self.acquire()['rows'][0]['state'],'blocked')
    def test_duplicate(self):
        result=self.acquire(self.plan[:2]);self.assertEqual([r['state'] for r in result['rows']],['pending_review','blocked'])
    def test_reviews_and_bridge(self):
        result=self.acquire();row=result['rows'][0];d=self.decision(row)
        reg=a.prepare_import(self.idx,result,[d],self.out);self.assertEqual(a.coverage(self.idx,reg)['reviewed_pages'],1)
        bank=a.bank.provisional_bank(reg,self.out,[d['page_id']]);self.assertEqual(len(bank),1);self.assertFalse(bank[0]['reviewed'])
    def test_unreviewed(self):
        result=self.acquire();d=self.decision(result['rows'][0]);d['model_reviewed']=False
        with self.assertRaises(ValueError): a.prepare_import(self.idx,result,[d],self.out)
    def test_tampering(self):
        result=self.acquire();r=result['rows'][0];(self.out/r['file']).write_bytes(b'wrong')
        with self.assertRaises(Exception): a.prepare_import(self.idx,result,[self.decision(r)],self.out)
    def test_no_overwrite(self):
        self.acquire()
        with self.assertRaises(FileExistsError): self.acquire()
    def test_endpoint(self):
        for url in ('https://evil.example/x','https://commons.wikimedia.org/wiki/x','https://upload.wikimedia.org/other/x','http://commons.wikimedia.org/w/api.php'):
            with self.assertRaises(ValueError): a.fetch(url,1,'test')
    def test_unknown_page(self):
        with self.assertRaises(ValueError):self.acquire([{'title':'File:test.png','candidate_page_ids':['wrong']}])
    def test_discovery(self):
        def api(*args):return json.dumps({'query':{'search':[{'title':'File:photo.jpg'},{'title':'Not a file'}]}}).encode()
        ids=[r['page_id'] for r in a.queue(self.idx)[:2]]
        self.assertEqual(a.discover(self.idx,ids,'test',api)['plan'],[{'title':'File:photo.jpg','candidate_page_ids':ids}])
    def test_discovery_scope(self):
        with self.assertRaises(ValueError): a.discover(self.idx,['bad'],'test',self.transport)
    def test_error_recorded(self):
        def bad(*args):raise OSError('offline')
        out=a.acquire(self.idx,self.plan[:1],self.out,'test',bad);self.assertEqual(out['rows'][0]['state'],'blocked');self.assertIn('offline',out['rows'][0]['error'])
