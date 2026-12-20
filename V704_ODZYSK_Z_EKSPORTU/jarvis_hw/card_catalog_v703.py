"""Run both OCR methods on the same input; keep raw reads and abstain on uncertainty."""
import argparse,json,hashlib
from pathlib import Path
from .card_catalog_v699 import run as baseline_run
from .card_catalog_v698 import load_catalog
from .card_ocr_v701 import scan
from .card_catalog_v702 import decide


def run(image,v25,v26):
    index=load_catalog(v25,v26)
    baseline=baseline_run(image,v25,v26)
    extra=scan(image)
    def key(r): return tuple(r['blue_box'])
    original={key(r):r for r in baseline['regions']}
    if len(original)!=len(extra) or set(original)!=set(map(key,extra)):
        raise ValueError('incompatible regions')
    rows=[dict(original[key(r)],reads=r['reads'],**{k:v for k,v in decide(original[key(r)],r['reads'],index).items() if k not in ('confirmed','valuation_allowed')}) for r in extra]
    return {'version':'V704 experimental','image_sha256':hashlib.sha256(Path(image).read_bytes()).hexdigest(),'unique_normalized_names':len(index),'regions':rows}

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('image');p.add_argument('v25');p.add_argument('v26');a=p.parse_args()
    print(json.dumps(run(a.image,a.v25,a.v26),ensure_ascii=False,indent=2))
