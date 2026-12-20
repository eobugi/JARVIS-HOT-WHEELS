import unittest, json, zipfile, io
from pathlib import Path
from PIL import Image
from preview_v16.layout_labels import tiles,translate,proposals,evaluate
from preview_v15.name_match import suggest
ROOT=Path(__file__).resolve().parents[1]
NAMES=["Ford GT40","Porsche 964","Mazda REPU"]
def line(text,box=(.1,.2,.3,.25),confidence=.9):
    return dict(text=text,box=box,confidence=confidence)
def result(*lines,file="a"):
    return dict(file=file,lines=lines)
class LayoutTest(unittest.TestCase):
    def test_tiles(self):
        parts=list(tiles(Image.new("RGB",(1000,800))))
        self.assertEqual(len(parts),5)
        self.assertEqual(parts[0][1],(0,0,1,1))
        self.assertEqual(parts[-1][1],(.4,.4,1,1))
        self.assertTrue(all(max(i.size)<=2400 for _,_,i in parts))
    def test_translate(self):
        self.assertEqual(translate((0,0,1,1),(.4,.4,1,1)),(.4,.4,1,1))
        self.assertEqual(translate((0,0,.5,.5),(0,0,.6,.6)),(0,0,.3,.3))
    def test_invalid_box(self):
        with self.assertRaises(ValueError):translate((.3,.2,.1,.4),(0,0,1,1))
    def test_repeat_merge(self):
        a=proposals([result(line("FORD GT40")),result(line("FORD GT40"),file="b")],{"a":(0,0,1,1),"b":(0,0,1,1)},NAMES)
        self.assertEqual(len(a),1);self.assertEqual(a[0]["observations"],2)
        self.assertFalse(a[0]["confirmed"])
    def test_distinct_copies(self):
        a=proposals([result(line("FORD GT40"),line("FORD GT40",(.1,.4,.3,.45)))],{"a":(0,0,1,1)},NAMES)
        self.assertEqual(len(a),2)
    def test_conflict(self):
        a=proposals([result(line("FORD GT40"),line("PORSCHE 964"))],{"a":(0,0,1,1)},NAMES)
        self.assertEqual(a[0]["status"],"conflict");self.assertFalse(a[0]["name"])
    def test_low_confidence(self):
        self.assertEqual(proposals([result(line("FORD GT40",confidence=.3))],{"a":(0,0,1,1)},NAMES),[])
    def test_no_match(self):
        self.assertEqual(proposals([result(line("HOT WHEELS"))],{"a":(0,0,1,1)},NAMES),[])
    def test_native_error(self):
        with self.assertRaises(RuntimeError):proposals([dict(file="a",error="failed",lines=[])],{"a":(0,0,1,1)},NAMES)
    def test_score(self):
        a=proposals([result(line("FORD GT40"),line("PORSCHE 964",(.5,.2,.6,.25)))],{"a":(0,0,1,1)},NAMES)
        r=[dict(id="1",box=[0,0,400,400],expected="Ford GT40"),dict(id="2",box=[400,0,800,400],expected="Mazda REPU"),dict(id="3",box=[0,400,400,800],expected="Porsche 964")]
        self.assertEqual(evaluate(a,r),dict(scored=3,correct=1,wrong=1,abstain=1,unknown_reference_suggestions=0,outside=0))
    def test_real_image_tiles(self):
        with zipfile.ZipFile(ROOT/"preview_v15/HOT_WHEELS_TEST_78.zip") as z:
            for c in json.loads(z.read("reference.json")):
                with Image.open(io.BytesIO(z.read(c["file"]))) as im:
                    self.assertEqual(len(list(tiles(im.convert("RGB")))),5)
if __name__=="__main__":unittest.main()
