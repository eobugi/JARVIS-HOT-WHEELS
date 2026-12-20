"""Blind label-strip annotations and batch comparison; never infer independence from hashes."""
import argparse,json
from pathlib import Path
from . import annotation,label_reference,replay_v46,transfer
from .workflow import read_input,read_saved,digest
from .evidence import FLAGS,box_valid
SCHEMA='jarvis-label-reference-v48'

def make_page(blob):
    return annotation.make_page(blob).replace('jarvis-blind-reference-v37',SCHEMA).replace('package_reference','label_reference').replace('obrysować każde opakowanie','obrysować każdy czytelny pasek z nazwą modelu').replace('także gdy nie ma opakowań','także gdy nie ma czytelnych etykiet').replace('JARVIS V37','JARVIS V48')

def known_hashes(extra=()):
    known=json.loads(read_input(Path(__file__).resolve().parents[1]/"known_development.json"))
    all_hashes=set(known)|set(extra)
    if not all(transfer.hash_ok(x) for x in all_hashes):raise ValueError("Bad known development hashes")
    return all_hashes

def validate(ref,blob,known):
    if not isinstance(ref,dict) or ref.get('schema')!=SCHEMA or ref.get('region_kind')!='label_reference':raise ValueError('Not a label-strip reference')
    converted=dict(ref,schema=annotation.SCHEMA,region_kind='package_reference');annotation.validate_reference(converted,blob)
    if ref['kind']=='independent_unverified' and ref['source_sha256'] in known_hashes(known):raise ValueError('Known development image')
    return ref

def evaluate(scan,blob,ref,catalog,known):
    ref=validate(ref,blob,known)
    if scan['source_sha256']!=ref['source_sha256'] or (scan['width'],scan['height'])!=(ref['width'],ref['height']):raise ValueError('Wrong scan')
    cat,*reports=replay_v46.run(scan,catalog)
    # Unknown text remains visible but excluded from name metrics; not an invented model.
    rows=[r for r in ref['regions'] if r['expected'] is not None]
    fixed=dict(source_sha256=ref['source_sha256'],rows=rows)
    results={n:dict(label_reference.compare(r,fixed,cat),kind=ref['kind']) for n,r in zip(('baseline','grouping','rescue'),reports)}
    return dict(schema='jarvis-holdout-v48',kind=ref['kind'],source_sha256=ref['source_sha256'],reference_sha256=digest(transfer.encoded(ref)),catalog_sha256=digest(read_input(catalog)),unknown_labels=len(ref['regions'])-len(rows),independence_verified=False,comparison=results,**FLAGS)

def main():
    p=argparse.ArgumentParser(description=__doc__);s=p.add_subparsers(dest='cmd',required=True);a=s.add_parser('annotate');a.add_argument('photo');a.add_argument('--out',required=True);b=s.add_parser('evaluate');b.add_argument('--saved-scan',required=True);b.add_argument('--reference',required=True);b.add_argument('--known-development',required=True);b.add_argument('--catalog',required=True);b.add_argument('--out',required=True);args=p.parse_args()
    if args.cmd=='annotate':annotation.write_html(args.out,make_page(read_input(args.photo)))
    else:
        scan,blob,*_=read_saved(args.saved_scan);known=json.loads(read_input(args.known_development));
        if not isinstance(known,list) or not all(transfer.hash_ok(h) for h in known):raise ValueError('Bad known hash list')
        transfer.write_new(args.out,evaluate(scan,blob,json.loads(read_input(args.reference)),args.catalog,set(known)))
if __name__=='__main__':main()
