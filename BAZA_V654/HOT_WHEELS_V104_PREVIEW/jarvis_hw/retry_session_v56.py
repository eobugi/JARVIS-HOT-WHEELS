"""One resumable, local V56 retry session, with capture and comparison provenance."""
import argparse,json
from pathlib import Path
from . import crop_retry_v49 as crops, vision_capture_v53 as capture, vision_merge_v54 as merge, retry_compare_v55 as compare
from .workflow import read_saved,read_input,digest
from .transfer import encoded,write_new,hash_ok

def run(saved,catalog,swift,session,reference=None,known=(),reference_photo=None,existing_crops=None,*,fixture_runner=None):
    scan,blob,*_=read_saved(saved);session=Path(session)
    if session.is_symlink():raise ValueError('Symlink session')
    session.mkdir(parents=True,exist_ok=True)
    cp=Path(existing_crops).resolve() if existing_crops else session/'crops'
    identity=dict(schema='jarvis-retry-session-v56',scan_sha256=digest(encoded(scan)),catalog_sha256=digest(read_input(catalog)),swift_sha256=digest(read_input(swift)),reference_sha256=digest(read_input(reference)) if reference else None,reference_photo_sha256=digest(read_input(reference_photo)) if reference_photo else None,known=sorted(known),crops_path=str(cp.resolve()),native_execution_claim=fixture_runner is None)
    meta=session/'session.json'
    if meta.exists():
        if json.loads(read_input(meta))!=identity:raise ValueError('Session input changed')
    else:write_new(meta,identity)
    if not cp.exists():
        if existing_crops:raise ValueError('Existing crop folder missing')
        crops.render(scan,blob,cp)
    p,results,journal=capture.collect(scan,cp,swift,session/'raw_vision',runner=fixture_runner,native=fixture_runner is None)
    r=merge.make_receipt(scan,p,results,journal);receipt=session/'receipt.json'
    if receipt.exists():
        if json.loads(read_input(receipt))!=r:raise ValueError('Saved receipt differs from journal')
    else:write_new(receipt,r)
    out=session/'comparison'
    if out.exists():
        # Never silently reuse a corrupted or unrelated comparison.
        expected={'comparison.json','before.json','after.json','merged_scan.json','review.html'}
        manifest={}
        for line in read_input(out/'MANIFEST.sha256').decode().splitlines():
            h,n=line.split('  ',1)
            if n not in expected or n in manifest or not hash_ok(h):raise ValueError('Invalid comparison manifest')
            manifest[n]=h
        if set(manifest)!=expected or any(digest(read_input(out/n))!=h for n,h in manifest.items()):raise ValueError('Comparison integrity failure')
        report=json.loads(read_input(out/'comparison.json'))
        if report.get('receipt_sha256')!=digest(read_input(receipt)) or report.get('catalog_sha256')!=identity['catalog_sha256'] or report.get('source_sha256')!=scan['source_sha256'] or report.get('reference_sha256')!=identity['reference_sha256']:raise ValueError('Comparison input mismatch')
    else:report=compare.execute(saved,cp,receipt,catalog,out,reference,known,reference_photo)
    return report

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for arg in ('saved-scan','catalog','swift','session','known-development'):p.add_argument('--'+arg,required=True)
    for arg in ('reference','reference-photo','existing-crops'):p.add_argument('--'+arg)
    a=p.parse_args();known=json.loads(read_input(a.known_development))
    if not isinstance(known,list) or not all(hash_ok(h) for h in known):raise ValueError('Invalid known hashes')
    r=run(a.saved_scan,a.catalog,a.swift,a.session,a.reference,set(known),a.reference_photo,a.existing_crops)
    print(json.dumps({k:v for k,v in r.items() if k not in ('before','after')},ensure_ascii=False))
if __name__=='__main__':main()
