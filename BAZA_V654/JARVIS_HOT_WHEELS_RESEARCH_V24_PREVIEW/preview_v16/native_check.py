"""M1 test of automatic label discovery. References used only for scoring."""
import sys,json,zipfile,hashlib,io,tempfile,subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from verify_release import verify
from app.device_check import swift_path
from PIL import Image, ImageOps
from preview_v16.layout_labels import tiles,proposals,evaluate

def main():
    print("SHA256 OK:",verify(ROOT),flush=True)
    swift=swift_path()
    if swift is None:raise SystemExit("Apple Vision requires macOS and Swift")
    vocabulary=json.loads((ROOT/"preview_v15/development_names.json").read_text())
    total={}
    with zipfile.ZipFile(ROOT/"preview_v15/HOT_WHEELS_TEST_78.zip") as z:
        cases=json.loads(z.read("reference.json"))
        for case in cases:
            blob=z.read(case["file"])
            if hashlib.sha256(blob).hexdigest()!=case["sha256"]:raise ValueError("Image integrity")
            with tempfile.TemporaryDirectory() as tmp:
                d=Path(tmp);locations={};paths=[]
                with Image.open(io.BytesIO(blob)) as src:
                    im=ImageOps.exif_transpose(src).convert("RGB")
                for name,box,tile in tiles(im):
                    target=d/name;tile.save(target);locations[name]=box;paths.append(str(target))
                r=subprocess.run([str(swift),str(ROOT/"preview_v16/vision_boxes.swift"),*paths],
                   capture_output=True,timeout=240)
                if r.returncode:raise RuntimeError(r.stderr.decode(errors="replace"))
                raw=json.loads(r.stdout)
                if sorted(x["file"] for x in raw)!=sorted(locations):raise ValueError("Missing or repeated tile")
                detected=proposals(raw,locations,vocabulary)
                stats=evaluate(detected,case["rows"])
                for key,val in stats.items():total[key]=total.get(key,0)+val
                print(json.dumps(dict(photo=case["file"],tiles=len(paths),ocr_lines=sum(len(x["lines"]) for x in raw),
                    label_proposals=len(detected),conflicts=sum(x["status"]=="conflict" for x in detected),
                    **stats),ensure_ascii=False),flush=True)
                for x in detected:print(json.dumps(x,ensure_ascii=False),flush=True)
    print(json.dumps(dict(**total,automatic_label_search=True,automatic_card_count=False,
        development=True,independent=False,confirmed=False,business_db_used=False,network_used=False)),flush=True)
if __name__=="__main__":main()
