import io,json,tempfile,unittest
from pathlib import Path
from PIL import Image
from jarvis_hw import dense_tiles_v104 as d
from jarvis_hw.evidence import FLAGS
from jarvis_hw.workflow import digest

class Dense(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
        b=io.BytesIO();Image.new('RGB',(320,240),'white').save(b,'PNG');self.blob=b.getvalue()
        self.s=dict(schema='jarvis-label-scan-v1',source_sha256=digest(self.blob),width=320,height=240,observations=[],**FLAGS)
        self.folder=self.root/'tiles';self.swift=self.root/'test.swift';self.swift.write_text('fixture')
    def test_cover(self):
        p=d.plan(self.s);self.assertEqual(len(p['regions']),20)
        for y in range(240):
            for x in range(320):self.assertTrue(any(l<=x<r and t<=y<b for l,t,r,b in (q['rect'] for q in p['regions'])))
    def test_render_verify_tamper(self):
        p=d.render(self.s,self.blob,self.folder);self.assertEqual(len(p['files']),40);self.assertEqual(d.verify(self.s,self.folder),p)
        (self.folder/p['files'][0]['file']).write_bytes(b'bad')
        with self.assertRaises(ValueError):d.verify(self.s,self.folder)
    def test_wrong_photo(self):
        with self.assertRaises(ValueError):d.render(self.s,b'wrong',self.folder)
    def test_replay_resume_and_mapping(self):
        d.render(self.s,self.blob,self.folder)
        def runner(paths):return json.dumps([dict(file=Path(x).name,lines=[dict(text='Test car',confidence=.9,box=[.2,.3,.8,.4])]) for x in paths]).encode()
        p,r,j=d.collect(self.s,self.folder,self.swift,self.root/'raw',runner);m,st=d.combine(self.s,p,r)
        self.assertEqual(st['added'],40);self.assertEqual(len(m['observations']),40);self.assertTrue(all(o['tile'].startswith('retry:dense:') for o in m['observations']))
        p2,r2,j2=d.collect(self.s,self.folder,self.swift,self.root/'raw',lambda _:self.fail('replayed batch'))
        self.assertEqual((p,r,j),(p2,r2,j2))
        (self.root/'raw/batch_0000.json').write_text('[]')
        with self.assertRaises(ValueError):d.collect(self.s,self.folder,self.swift,self.root/'raw',runner)
    def test_prior_identity(self):
        p=d.render(self.s,self.blob,self.folder);r=[dict(file=f['file'],lines=[]) for f in p['files']]
        with self.assertRaises(ValueError):d.combine(self.s,p,r,dict(self.s,source_sha256='0'*64))
    def test_invalid_bounds(self):
        p=d.render(self.s,self.blob,self.folder);r=[dict(file=f['file'],lines=[]) for f in p['files']];r[0]['lines']=[dict(text='x',confidence=.9,box=[-.1,.2,.3,.4])]
        m,st=d.combine(self.s,p,r);self.assertEqual(st['quarantined'],1);self.assertFalse(m['observations'])
if __name__=='__main__':unittest.main()
