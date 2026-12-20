"""V46: isolated offline replay, auditable comparison and optional HTML review."""
import argparse,json, tempfile,shutil
from pathlib import Path
from .transfer import verify_packet
from .workflow import read_input,digest,review_html,read_saved
from .rank import Catalog
from .evidence import FLAGS,report
from .spatial import auto_regions
from .label_groups import group
from .rescue import Rescue
from .label_reference import validate,compare

def run(scan,catalog):
    cat=Catalog(catalog);g,u=auto_regions(scan);base=report(cat,scan,g,u,'auto_text_regions');g,u=group(scan);spatial=report(cat,scan,g,u,'auto_text_regions');rescue=Rescue(cat)
    improved=dict(spatial,mode='v46_label_lines',rows=[dict(id=i,box=b,**rescue.combine(o)) for i,b,o in g]);return cat,base,spatial,improved

def execute(catalog,out,packet=None,saved=None,photo=None,reference=None):
    if bool(packet)==bool(saved):raise ValueError('Choose exactly one OCR input')
    out=Path(out)
    if out.exists():raise FileExistsError(out)
    if saved:scan,blob,_,hashes,_=read_saved(saved);photo_hash_verified=True
    else:scan=verify_packet(json.loads(read_input(packet)));blob=read_input(photo) if photo else None;photo_hash_verified=bool(blob and digest(blob)==scan['source_sha256'])
    ref=json.loads(read_input(reference)) if reference else None
    if blob and not photo_hash_verified and not ref:raise ValueError('Unverified image requires explicit development reference')
    if ref:
        if blob is None:raise ValueError('Photo required for reference')
        validate(ref,scan,blob)
    cat,*reports=run(scan,catalog)
    result=dict(schema='jarvis-replay-v46',photo_hash_verified=photo_hash_verified,catalog_sha256=digest(read_input(catalog)),native_ocr_executed=False,**FLAGS)
    if ref:result['comparison']={n:compare(r,ref,cat) for n,r in zip(('baseline','grouping','rescue'),reports)}
    out.parent.mkdir(parents=True,exist_ok=True);tmp=Path(tempfile.mkdtemp(prefix='.v46-',dir=out.parent))
    try:
        for n,r in zip(('baseline','grouping','report'),reports):(tmp/(n+'.json')).write_text(json.dumps(r,ensure_ascii=False,indent=2)+'\n')
        (tmp/'comparison.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
        if blob:
            from PIL import Image,ImageOps
            import io
            with Image.open(io.BytesIO(blob)) as im:
                if ImageOps.exif_transpose(im).size!=(scan['width'],scan['height']):raise ValueError('Photo dimensions mismatch')
            (tmp/'review.html').write_text(review_html(reports[-1],blob).replace('JARVIS V31','JARVIS V46'))
        (tmp/'MANIFEST.sha256').write_text(''.join(f'{digest(p.read_bytes())}  {p.name}\n' for p in sorted(tmp.iterdir())))
        if out.exists():raise FileExistsError(out)
        tmp.rename(out)
    finally:
        if tmp.exists():shutil.rmtree(tmp)
    return result

def main():
    p=argparse.ArgumentParser(description=__doc__);g=p.add_mutually_exclusive_group(required=True);g.add_argument('--packet');g.add_argument('--saved-scan');p.add_argument('--catalog',required=True);p.add_argument('--photo');p.add_argument('--reference');p.add_argument('--out',required=True);a=p.parse_args();r=execute(a.catalog,a.out,a.packet,a.saved_scan,a.photo,a.reference);print(json.dumps(r if not r.get('comparison') else {**r,'comparison':{k:v['summary'] for k,v in r['comparison'].items()}},ensure_ascii=False))
if __name__=='__main__':main()
