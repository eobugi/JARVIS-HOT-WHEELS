"""Experimental full image-to-name-candidate pipeline, without production writes."""
from .card_ocr_v697 import scan
from .card_catalog_v698 import load_catalog, analyze


def run(image,v25,v26):
    index=load_catalog(v25,v26)
    return {'unique_normalized_names':len(index),'regions':analyze(scan(image),index)}

if __name__=='__main__':
    import argparse,json
    p=argparse.ArgumentParser();p.add_argument('image');p.add_argument('v25');p.add_argument('v26');a=p.parse_args()
    print(json.dumps(run(a.image,a.v25,a.v26),ensure_ascii=False,indent=2))
