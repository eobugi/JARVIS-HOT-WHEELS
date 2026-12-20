"""Reproducible V46 acceptance receipt, independent of absolute paths and tile aliases."""
import argparse,json,platform
from collections import Counter
from . import replay_v46,transfer
from .workflow import read_saved,read_input,digest
from .evidence import FLAGS,validate_observations

def normalized(scan):
    tiles={}; rows=[]
    for o in validate_observations(scan):
        rows.append(dict(text=o['text'],box=o['box'],confidence=o['confidence'],tile=tiles.setdefault(o['tile'],str(len(tiles)+1))))
    return dict(source_sha256=scan['source_sha256'],width=scan['width'],height=scan['height'],observations=rows)

def receipt(scan,catalog,photo_verified=False):
    cat,*reports=replay_v46.run(scan,catalog)
    results=[]
    for r in reports:
        semantic=[{k:x[k] for k in ('id','box','status','confirmed')}|{k:[(c['name'],c['score']) for c in x[k]] for k in ('candidates','excluded_scope')} for x in r['rows']]
        results.append(dict(mode=r['mode'],regions=len(r['rows']),unassigned=len(r['unassigned']),statuses=dict(Counter(x['status'] for x in r['rows'])),semantic_sha256=digest(transfer.encoded(semantic))))
    return dict(schema='jarvis-acceptance-v47',source_sha256=scan['source_sha256'],ocr_sha256=digest(transfer.encoded(normalized(scan))),catalog_sha256=digest(read_input(catalog)),catalog_keys=cat.eligible_count,reports=results,environment=dict(os=platform.system(),machine=platform.machine(),python=platform.python_version()),photo_verified_locally=photo_verified,native_ocr_executed=False,**FLAGS)

def compare(expected,actual):
    fields=('schema','source_sha256','ocr_sha256','catalog_sha256','catalog_keys','reports')
    return dict(matches=all(expected.get(k)==actual.get(k) and k in expected and k in actual for k in fields),differences=[k for k in fields if k not in expected or k not in actual or expected[k]!=actual[k]],physical_acceptance_verified=False)

def main():
    p=argparse.ArgumentParser(description=__doc__);g=p.add_mutually_exclusive_group(required=True);g.add_argument('--packet');g.add_argument('--saved-scan');p.add_argument('--catalog',required=True);p.add_argument('--expected');p.add_argument('--out',required=True);a=p.parse_args()
    scan=read_saved(a.saved_scan)[0] if a.saved_scan else transfer.verify_packet(json.loads(read_input(a.packet)))
    r=receipt(scan,a.catalog,bool(a.saved_scan));transfer.write_new(a.out,r)
    print(json.dumps({'receipt':r,'comparison':compare(json.loads(read_input(a.expected)),r) if a.expected else None},ensure_ascii=False))
if __name__=='__main__':main()
