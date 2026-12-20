"""V32: explicit, image-free transfer of saved OCR. Text may still be personal."""
import argparse, json, os
from pathlib import Path
from .workflow import read_saved, read_input, digest
from .evidence import FLAGS, validate_observations, manual_regions, report
from .rank import Catalog
from .spatial import auto_regions
from .evaluate import evaluate

SCHEMA='jarvis-ocr-transfer-v1'
def encoded(obj):
    return json.dumps(obj,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode('utf-8')
def hash_ok(value):
    return isinstance(value,str) and len(value)==64 and all(c in '0123456789abcdef' for c in value)
def export_scan(folder, *, consent=False):
    if consent is not True: raise ValueError('OCR text may contain private information; explicit export consent required')
    scan,_,_,hashes,_=read_saved(folder)
    reduced={k:scan[k] for k in ('schema','source_sha256','width','height',*FLAGS)}
    reduced['observations']=[{k:o[k] for k in ('text','box','confidence','tile')} for o in validate_observations(scan)]
    # Tile names are not needed as real paths. Keep only the relationship between tiles.
    tiles={}
    for o in reduced['observations']:
        o['tile']=tiles.setdefault(o['tile'],f'T{len(tiles)+1:04d}')
    return {'schema':SCHEMA,'scan':reduced,'scan_sha256':digest(encoded(reduced)),
            'original_scan_sha256':hashes['scan.json'],'original_photo_sha256':scan['source_sha256'],
            'photo_included':False,'original_native_ocr_claim':scan.get('native_ocr') is True}
def verify_packet(packet):
    keys={'schema','scan','scan_sha256','original_scan_sha256','original_photo_sha256','photo_included','original_native_ocr_claim'}
    if not isinstance(packet,dict) or set(packet)!=keys or packet['schema']!=SCHEMA or packet['photo_included'] is not False or type(packet['original_native_ocr_claim']) is not bool: raise ValueError('Invalid transfer schema')
    s=packet['scan']; validate_observations(s)
    if set(s)!={'schema','source_sha256','width','height','observations',*FLAGS}: raise ValueError('Unexpected fields in reduced scan')
    if any(set(o)!={'text','box','confidence','tile'} for o in s['observations']): raise ValueError('Unexpected observation fields')
    if not all(hash_ok(packet[k]) for k in ('scan_sha256','original_scan_sha256','original_photo_sha256')) or packet['scan_sha256']!=digest(encoded(s)) or packet['original_photo_sha256']!=s['source_sha256']: raise ValueError('Transfer hash mismatch')
    return s

def replay(packet,catalog,regions=None,reference=None):
    s=verify_packet(packet); cat=Catalog(catalog)
    g,u=manual_regions(s,regions) if regions is not None else auto_regions(s)
    r=report(cat,s,g,u,'manual_regions' if regions is not None else 'auto_text_regions')
    r['transfer']={'reduced_scan_sha256':packet['scan_sha256'],'original_scan_sha256_claim':packet['original_scan_sha256'],'photo_verified_locally':False,'native_ocr_verified_locally':False,'catalog_sha256':digest(read_input(catalog))}
    return {'report':r,'metrics':evaluate(r,reference) if reference is not None else None}

def write_new(path,obj):
    # Never overwrite an existing export; no automatic sending.
    payload=encoded(obj)+b'\n'
    with os.fdopen(os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600),'wb') as f:f.write(payload)
def main():
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='cmd',required=True)
    e=sub.add_parser('export');e.add_argument('folder');e.add_argument('--out',required=True);e.add_argument('--allow-ocr-text',action='store_true')
    r=sub.add_parser('replay');r.add_argument('packet');r.add_argument('--catalog',required=True);r.add_argument('--out',required=True);r.add_argument('--regions');r.add_argument('--reference')
    a=p.parse_args()
    if a.cmd=='export':result=export_scan(a.folder,consent=a.allow_ocr_text)
    else:result=replay(json.loads(read_input(a.packet)),a.catalog,json.loads(read_input(a.regions)) if a.regions else None,json.loads(read_input(a.reference)) if a.reference else None)
    write_new(a.out,result);print(a.out)
if __name__=='__main__':main()
