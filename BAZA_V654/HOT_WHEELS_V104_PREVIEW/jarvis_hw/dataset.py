"""V38: register verified image/reference pairs, segregate development and holdout."""
import argparse,json,re
from pathlib import Path
from .annotation import validate_reference
from .transfer import write_new,hash_ok
from .workflow import read_input,read_saved,digest
from .geometry import historical_reference

SCHEMA='jarvis-evaluation-dataset-v38'

def historical_hashes(path):
    return {r['source_sha256'] for r in historical_reference(json.loads(read_input(path)))}

def known_project_hashes(test78,m1_fragment):
    hashes=historical_hashes(test78)
    # The saved M1 replay fragment explicitly reports photo SHA256, not the scan hash.
    raw=read_input(m1_fragment).decode('utf-8')
    found=set(re.findall(r'"sha256"\s*:\s*"([a-f0-9]{64})"',raw))
    if not found:raise ValueError('No historical M1 photo hashes found')
    return hashes|found

def build(entries,known_development):
    if not isinstance(entries,list) or not 1<=len(entries)<=100:raise ValueError('Invalid dataset size')
    if any(not hash_ok(h) for h in known_development):raise ValueError('Invalid known development hash')
    seen=set();rows=[]
    for e in entries:
        if not isinstance(e,dict) or set(e)!={'scan','reference'}:raise ValueError('Invalid entry')
        scan,blob,_,hashes,_=read_saved(e['scan']); rb=read_input(e['reference']); ref=validate_reference(json.loads(rb),blob); h=scan['source_sha256']
        if h in seen:raise ValueError('Duplicate photo in dataset')
        seen.add(h)
        if ref['kind']=='independent_unverified' and h in known_development:raise ValueError('Known development image cannot enter holdout')
        rows.append(dict(scan=str(Path(e['scan']).resolve()),reference=str(Path(e['reference']).resolve()),photo_sha256=h,scan_sha256=hashes['scan.json'],reference_sha256=digest(rb),kind=ref['kind'],regions=len(ref['regions'])))
    return dict(schema=SCHEMA,known_development_sha256=sorted(known_development),entries=rows,independence_verified=False)

def verify(registry):
    if not isinstance(registry,dict) or set(registry)!={'schema','known_development_sha256','entries','independence_verified'} or registry['schema']!=SCHEMA or registry['independence_verified'] is not False:raise ValueError('Invalid registry')
    rebuilt=build([{k:e[k] for k in ('scan','reference')} for e in registry['entries']],set(registry['known_development_sha256']))
    if rebuilt!=registry:raise ValueError('Dataset changed after registration')
    return rebuilt

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('entries');p.add_argument('--test78',required=True);p.add_argument('--m1-fragment',required=True);p.add_argument('--known-development',help='JSON list of additional development photo hashes');p.add_argument('--out',required=True);a=p.parse_args();known=known_project_hashes(a.test78,a.m1_fragment)
    if a.known_development:known.update(json.loads(read_input(a.known_development)))
    write_new(a.out,build(json.loads(read_input(a.entries)),known))
if __name__=='__main__':main()
