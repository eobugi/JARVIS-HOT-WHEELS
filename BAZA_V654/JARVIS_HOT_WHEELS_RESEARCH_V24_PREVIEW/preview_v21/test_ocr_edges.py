import unittest, copy, tempfile, json
from pathlib import Path
from preview_v17.scan import validate, normalize_box, analyze
from preview_v17.cli import run_scan
from preview_v17.test_workflow import image, vocab, fake

# Exact geometry copied from the user's M1 diagnostic. No native OCR simulated as real.
BOXES=[[-9.740820615836537e-10,0.8328488373909548,0.059386974224737425,0.8430232556858508],[-1.1389375679526547e-09,0.01453488391733393,0.09596928856696066,0.023255813902433475],[-1.4711981711798688e-05,0.16564649938294485,0.061435059007188125,0.1759232678797894],[-9.381664620530125e-10,0.7340116280200708,0.09021113321193641,0.7427325580051704]]

def edge_fake(parts):
    raw=fake(parts)
    for i,b in enumerate(BOXES):raw[2 if i==0 else 4]['lines'].append(dict(text='FORD GT40',confidence=.9,box=b.copy()))
    return raw

class Edges(unittest.TestCase):
    def test_reported_four(self):
        for b in BOXES:
            self.assertEqual(normalize_box(b),[0,*b[1:]])
    def test_upper_and_lower(self):
        self.assertEqual(normalize_box([-.00005,0,1.00005,1]),[0,0,1,1])
    def test_bad_values(self):
        for b in ([0,0,1.001,1],[-.001,0,.2,.3],[0,0,float('nan'),1],[False,0,1,1],[0,0,float('inf'),1],[0,0,'1',1],None):
            with self.subTest(b=b):
                with self.assertRaises(ValueError):normalize_box(b)
    def test_degenerate(self):
        for b in ([-.00005,0,0,1],[.3,.4,.2,.5],[0,.5,1,.5]):
            with self.assertRaises(ValueError):normalize_box(b)
    def test_no_mutation(self):
        a=[dict(file='a',lines=[dict(text='x',confidence=1,box=BOXES[0].copy())])];before=copy.deepcopy(a)
        n=validate(a,{'a':(0,0,1,1)})
        self.assertEqual(a,before);self.assertEqual(n[0]['lines'][0]['box'][0],0)
    def test_scan_preserves_evidence(self):
        r=analyze(image(),vocab(),edge_fake)
        self.assertEqual(len(r['ocr_edge_corrections']),4);self.assertEqual(r['raw_ocr'][2]['lines'][0]['box'],BOXES[0]);self.assertEqual(len(r['observations']),6);self.assertFalse(r['native_ocr'])
        self.assertTrue(all(0<=x<=1 for o in r['observations'] for x in o['box']))
    def test_cli_writes_review(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'test.png';p.write_bytes(image());out=Path(d)/'scan';s=run_scan([p],out,development=True,recognizer=edge_fake);f=out/s[0]['folder'];self.assertTrue((f/'review.html').is_file());self.assertEqual(len(json.loads((f/'scan.json').read_text())['ocr_edge_corrections']),4)
