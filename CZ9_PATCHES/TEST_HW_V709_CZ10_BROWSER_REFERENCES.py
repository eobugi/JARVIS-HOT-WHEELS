import io,json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image
import HW_V709_CZ10_BROWSER_REFERENCES as m
class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name).resolve()
        self.page=self.root/'test.html';self.assets=self.root/'test_files';self.assets.mkdir()
        self.target=self.root/'out';self.target.mkdir()
        self.index=self.root/'index.json'
        self.url='https://hotwheels.fandom.com/wiki/List_of_2026_Hot_Wheels'
        self.names=['BMW M4 GT3','Toyota Supra']
        self.rows=[]
        for n in self.names:
            u='https://hotwheels.fandom.com/wiki/'+n.replace(' ','_')+'?oldid=123'
            self.rows.append(dict(name=n,title=n,source=u,page_id=m.sha(u.encode()),scope='eligible'))
        raw=json.dumps(dict(schema='jarvis-fandom-index-v709',rows=self.rows)).encode()
        self.index.write_bytes(raw)
        self.patch=patch.object(m,'INDEX_SHA',m.sha(raw));self.patch.start();self.addCleanup(self.patch.stop)
        for i,c in enumerate(('red','blue')):
            im=Image.new('RGB',(110,70),c);im.save(self.assets/f'{i}.png')
    def read(self,p,limit):
        if p.is_symlink():raise ValueError('symlink')
        r=p.read_bytes()
        if len(r)>limit:raise ValueError('limit')
        return r
    def run_page(self,s):
        self.page.write_text(s)
        return m.collect(self.page,self.assets,self.url,self.index,self.target,self.read)
    def test_exact_row(self):
        r=self.run_page('<table><tr><td><a href="/wiki/BMW_M4_GT3">car</a></td><td><img src="test_files/0.png"></td></tr></table>')
        self.assertEqual(r['candidates'][0]['models'][0]['name'],self.names[0])
        self.assertFalse(r['candidates'][0]['model_reviewed'])
        self.assertEqual(r['approved'],0)
    def test_no_invention(self):
        r=self.run_page('<img src="test_files/0.png" alt="BMW GT">')
        self.assertEqual(r['candidates'][0]['models'],[])
    def test_ambiguity_and_duplicate(self):
        r=self.run_page('<img src="test_files/0.png" alt="BMW M4 GT3"><img src="test_files/0.png" alt="Toyota Supra">')
        self.assertEqual(len(r['candidates']),1)
        self.assertEqual(len(r['candidates'][0]['models']),2)
        self.assertEqual(r['skipped']['duplicates'],1)
    def test_path_escape(self):
        r=self.run_page('<img src="test_files/%2e%2e/other.png"><img src="https://evil.test/image.png"><img src="/etc/test.png">')
        self.assertEqual(r['candidates'],[])
    def test_symlink_and_invalid(self):
        (self.assets/'link.png').symlink_to(self.assets/'0.png');(self.assets/'bad.png').write_text('invalid')
        r=self.run_page('<img src="test_files/link.png"><img src="test_files/bad.png">')
        self.assertFalse(r['candidates'])
    def test_report_and_escaping(self):
        r=self.run_page('<img src="test_files/0.png" alt="&lt;script&gt;">')
        row=r['candidates'][0]
        self.assertEqual(m.sha((self.target/row['file']).read_bytes()),row['sha256'])
        self.assertNotIn('<script>',(self.target/'review.html').read_text())
        self.assertEqual(json.loads((self.target/'candidates.json').read_text()),r)
    def test_limits(self):
        with patch.object(m,'MAX_IMAGES',1):
            r=self.run_page('<img src="test_files/0.png"><img src="test_files/1.png">')
        self.assertEqual(len(r['candidates']),1);self.assertEqual(r['skipped']['batch_limit'],1)
    def test_bad_index(self):
        self.index.write_text('{}')
        with self.assertRaises(ValueError):self.run_page('<img src="test_files/0.png">')
    def test_output_collision(self):
        (self.target/'review.html').write_text('preserve')
        with self.assertRaises(FileExistsError):self.run_page('<img src="test_files/0.png">')
        self.assertEqual((self.target/'review.html').read_text(),'preserve')
    def test_source_domain(self):
        self.url='https://notfandom.test/wiki'
        with self.assertRaises(ValueError):self.run_page('')
if __name__=='__main__':unittest.main()
