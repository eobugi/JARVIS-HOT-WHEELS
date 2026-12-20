"""Capture verified V71/V75/V86 originals; reconstruct a separate relocatable derivative."""
from copy import deepcopy
import json
from pathlib import Path
from . import draft_batch_v75 as batch, operations_v86 as ops, item_review_v73 as review, sku_pricing_v74 as price
from .stock_verify_v72 import blob, verify, verified_files, FILES
from .transfer import encoded, write_new, hash_ok
from .workflow import digest
from .listing_register_v77 import fields, identifier

MAX_PHOTO_BYTES=256*1024*1024  # explicit offline memory budget for a single capture


def _json(root, name): return json.loads(blob(root, name))

def _copy_bytes(out, data):
    with out.open('xb') as f: f.write(data)

def _tree(root):
    if root.is_symlink() or not root.is_dir(): raise ValueError('Invalid package directory')
    result={}
    for p in root.rglob('*'):
        if p.is_symlink(): raise ValueError('Symlink in package')
        if p.is_file():
            name=p.relative_to(root).as_posix()
            if name!='manifest.json': result[name]=digest(blob(p.parent,p.name))
        elif not p.is_dir(): raise ValueError('Unsupported package entry')
    return result

def _copy_export(src, dst, names):
    data,manifest=verified_files(src,names)
    dst.mkdir(mode=0o700)
    for n,b in data.items(): _copy_bytes(dst/n,b)
    # preserve exact original manifest bytes
    _copy_bytes(dst/'manifest.json',blob(src,'manifest.json'))
    if verified_files(dst,names)[1]!=manifest: raise ValueError('Source changed')


def _photos(review_packet,ledger):
    return [p for r in review_packet['rows'] for p in r['photos']]+[p for e in ledger['events'] if e['type']=='relist_review' for p in e['photos']]


def capture(spec,out,*,confirmed=False):
    if confirmed is not True: raise ValueError('Explicit local photo archive confirmation required')
    fields(spec,'id receipt batch operations'); identifier(spec['id'])
    receipt,b,operation=(Path(spec[k]).resolve() for k in ('receipt','batch','operations'))
    if any(Path(spec[k]).is_symlink() for k in ('receipt','batch','operations')): raise ValueError('Symlink source')
    stock=verify(receipt); _,_,_,data,bmanifest=batch.verify_batch(receipt,b)
    ledger,report=ops.verify_export(receipt,b,operation)
    rev=json.loads(data['review.json']); photos={}; total=0
    for p in _photos(rev,ledger):
        old=Path(p['path']); checked=review.photo(str(old)); sha=checked['sha256']
        if sha!=p['sha256']: raise ValueError('Photo changed')
        name=sha+old.suffix.lower(); raw=blob(old.parent,old.name,50*1024*1024)
        if digest(raw)!=sha: raise ValueError('Photo changed during capture')
        if str(old) not in photos: total+=len(raw)
        if total>MAX_PHOTO_BYTES: raise ValueError('Photo archive exceeds configured local limit')
        photos[str(old)]=(name,raw)
    out=Path(out).resolve()
    if any(out==p or p in out.parents for p in (receipt,b,operation)): raise ValueError('Package must be separate')
    out.mkdir(mode=0o700)
    _copy_export(receipt,out/'receipt',FILES)
    _copy_export(b,out/'batch',tuple(bmanifest))
    _copy_export(operation,out/'operations',('ledger.json','report.json','report.html'))
    (out/'photos').mkdir(mode=0o700)
    for name,raw in photos.values():
        p=out/'photos'/name
        if not p.exists(): _copy_bytes(p,raw)
    # Recheck source and captured metadata; no claim of external authentication.
    if verify(receipt)!=stock or batch.verify_batch(receipt,b)[4]!=bmanifest or ops.verify_export(receipt,b,operation)!=(ledger,report): raise ValueError('Source changed during capture')
    meta=dict(schema='jarvis-portable-v92',id=spec['id'],photo_map={k:v[0] for k,v in photos.items()},original_batch=str(b),original_verified_at_capture=True,source_authenticated=False)
    write_new(out/'capture.json',meta)
    manifest=_tree(out);write_new(out/'manifest.json',manifest)
    return dict(package_sha256=digest(encoded(manifest)),photo_files=len(set(meta['photo_map'].values())),originals_preserved=True)


def inspect(folder,*,expected_sha256=None):
    root=Path(folder)
    if root.is_symlink() or not root.is_dir(): raise ValueError('Invalid package')
    manifest=_json(root,'manifest.json'); actual=_tree(root)
    if manifest!=actual: raise ValueError('Package manifest mismatch')
    anchor=digest(encoded(manifest))
    if expected_sha256 is not None and (not hash_ok(expected_sha256) or anchor!=expected_sha256): raise ValueError('Package anchor mismatch')
    meta=_json(root,'capture.json');fields(meta,'schema id photo_map original_batch original_verified_at_capture source_authenticated')
    if meta['schema']!='jarvis-portable-v92' or meta['original_verified_at_capture'] is not True or meta['source_authenticated'] is not False: raise ValueError('Invalid capture metadata')
    identifier(meta['id'])
    if not isinstance(meta['original_batch'],str) or not Path(meta['original_batch']).is_absolute(): raise ValueError('Invalid original batch path')
    stock=verify(root/'receipt')
    rev=_json(root/'batch','review.json'); pricing=_json(root/'batch','pricing.json'); bm=_json(root/'batch','manifest.json')
    names=batch.photo_names(rev,pricing)
    bd,_=verified_files(root/'batch',(*batch.BASE,*(n for entries in names.values() for n,e in entries)))
    if json.loads(bd['receipt_binding.json'])!=stock['manifest']: raise ValueError('Receipt binding changed')
    for entries in names.values():
        for n,e in entries:
            if digest(bd[n])!=e['sha256']: raise ValueError('Original copied photo mismatch')
    od,_=verified_files(root/'operations',('ledger.json','report.json','report.html'))
    ledger=json.loads(od['ledger.json']); report=json.loads(od['report.json'])
    if ledger['base_sha256']!=digest(encoded(bm)) or report['base_sha256']!=ledger['base_sha256'] or report['ledger_sha256']!=digest(encoded(ledger)) or ops.render(report).encode()!=od['report.html']: raise ValueError('Original operations binding mismatch')
    expected={}
    for p in _photos(rev,ledger):
        path=Path(p['path']); name=p['sha256']+path.suffix.lower()
        if not path.is_absolute() or not hash_ok(p['sha256']) or path.suffix.lower() not in ('.jpg','.jpeg','.png','.webp'): raise ValueError('Invalid photo mapping')
        expected[str(path)]=name
    if meta['photo_map']!=expected: raise ValueError('Photo map mismatch')
    for name in set(expected.values()):
        p=root/'photos'/name
        if review.photo(str(p.resolve()))['sha256']!=name.split('.')[0]: raise ValueError('Portable photo mismatch')
    allowed={'capture.json',*(f'receipt/{n}' for n in (*FILES,'manifest.json')),*(f'batch/{n}' for n in (*bm,'manifest.json')),*(f'operations/{n}' for n in ('ledger.json','report.json','report.html','manifest.json')),*(f'photos/{n}' for n in expected.values())}
    if set(manifest)!=allowed: raise ValueError('Unexpected package files')
    return meta,anchor,rev,pricing,ledger,report


def _relocate_report(obj,paths):
    # Only structured photo paths may change. Notes and business data remain byte-for-byte in meaning.
    if isinstance(obj,list): return [_relocate_report(v,paths) for v in obj]
    if isinstance(obj,dict): return {k:(paths.get(v,v) if k=='path' and isinstance(v,str) else _relocate_report(v,paths)) for k,v in obj.items()}
    return obj



def _report_paths(ledger, report, paths, batch_paths):
    """Use anchored draft evidence for historical canonical aliases, even if originals vanished.

    V24 resolves photo paths, while V83 events preserve the supplied path. On macOS
    /var and /private/var can identify the same file. Do not resolve old paths now:
    the original filesystem may be gone. Pair the anchored report and ledger by
    replay order, SKU, date and exact photo digest, rejecting conflicting aliases.
    """
    result = dict(paths)
    def bind(old, new):
        if not isinstance(old, str) or not Path(old).is_absolute():
            raise ValueError('Invalid historical photo alias')
        if old in result and result[old] != new:
            raise ValueError('Conflicting historical photo alias')
        result[old] = new
    for old, new in batch_paths.items():
        bind(old, new)
    events = [e for e in ledger['events'] if e['type'] == 'relist_review']
    reviews = report['relist_reviews']
    if len(events) != len(reviews):
        raise ValueError('Historical review count mismatch')
    for event, reviewed in zip(events, reviews):
        photos = event['photos']
        draft = reviewed['draft']
        hashes = [p['sha256'] for p in photos]
        if (reviewed['sku'] != event['sku'] or reviewed['on'] != event['on']
                or draft['sku'] != event['sku'] or reviewed['photo_sha256'] != hashes
                or [p['sha256'] for p in draft['photos']] != hashes):
            raise ValueError('Historical review evidence mismatch')
        for original, evidence in zip(photos, draft['photos']):
            bind(evidence['path'], paths[original['path']])
    return result


def restore(folder,out,*,expected_sha256,confirmed=False):
    if confirmed is not True or not hash_ok(expected_sha256): raise ValueError('Explicit restore and recorded package anchor required')
    if Path(folder).is_symlink(): raise ValueError('Symlink package')
    root=Path(folder).resolve();meta,anchor,rev,pricing,ledger,old=inspect(root,expected_sha256=expected_sha256)
    out=Path(out).resolve()
    if out==root or root in out.parents: raise ValueError('Restore outside package')
    out.mkdir(mode=0o700)
    _copy_export(root/'receipt',out/'receipt',FILES)
    (out/'photos').mkdir(mode=0o700)
    for n in set(meta['photo_map'].values()): _copy_bytes(out/'photos'/n,blob(root/'photos',n,50*1024*1024))
    paths={k:str(out/'photos'/n) for k,n in meta['photo_map'].items()}
    decisions=deepcopy(rev['input'])
    for row in decisions['rows']: row['photos']=[paths[p] for p in row['photos']]
    r=review.prepare(out/'receipt',decisions)
    # Exact review except the input/output absolute paths.
    expected=deepcopy(rev);expected['input']=decisions;expected=_relocate_report(expected,paths)
    if r!=expected: raise ValueError('Review semantic mismatch')
    pd=deepcopy(pricing['input']);pd['review_sha256']=digest(encoded(r));p=price.prepare(out/'receipt',r,pd)
    expected=deepcopy(pricing);expected['review_sha256']=pd['review_sha256'];expected['input']=pd
    if p!=expected: raise ValueError('Pricing semantic mismatch')
    batch.export(out/'receipt',r,p,out/'batch',confirmed=True)
    restored=batch.verify_batch(out/'receipt',out/'batch')
    batch_paths={str(Path(meta['original_batch'])/n):str(out/'batch'/n) for entries in restored[2].values() for n,e in entries}
    if restored[0]!=_relocate_report(_json(root/'batch','drafts.json'),batch_paths): raise ValueError('Draft semantic mismatch')
    new=deepcopy(ledger);new['base_sha256']=digest(encoded(restored[4]))
    for e in new['events']:
        if e['type']=='relist_review':
            for ph in e['photos']: ph['path']=paths[ph['path']]
    report=ops.export(out/'receipt',out/'batch',new,out/'operations')
    expected=_relocate_report(old,_report_paths(ledger,old,paths,batch_paths));expected['base_sha256']=new['base_sha256'];expected['ledger_sha256']=digest(encoded(new))
    if report!=expected: raise ValueError('Operations semantic mismatch')
    ops.verify_export(out/'receipt',out/'batch',out/'operations')
    spec=dict(id=meta['id'],receipt=str(out/'receipt'),batch=str(out/'batch'),operations=str(out/'operations'))
    write_new(out/'restore.json',dict(schema='jarvis-restore-v92',package_sha256=anchor,original_ledger_sha256=digest(encoded(ledger)),restored_ledger_sha256=digest(encoded(new)),spec=spec,source_authenticated=False,derived_copy=True))
    return spec
