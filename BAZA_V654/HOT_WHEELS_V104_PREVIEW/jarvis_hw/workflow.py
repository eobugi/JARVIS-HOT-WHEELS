"""V31: standalone offline replay and review bundle. No production DB or network."""
import argparse, csv, hashlib, html, io, json, os, tempfile, shutil
from pathlib import Path
from .rank import Catalog
from .evidence import manual_regions,report,validate_observations
from .spatial import auto_regions
from .evaluate import evaluate

def digest(b): return hashlib.sha256(b).hexdigest()
def read_input(p):
    p=Path(p)
    if p.is_symlink() or not p.is_file(): raise ValueError(f'Invalid input {p}')
    if p.stat().st_size>30_000_000: raise ValueError('Input too large')
    return p.read_bytes()
def read_saved(folder):
    folder=Path(folder)
    if folder.is_symlink(): raise ValueError('Symlink folder')
    hashes=json.loads(read_input(folder/'evidence_hashes.json'))
    if not isinstance(hashes,dict): raise ValueError('Invalid evidence manifest')
    sources=[n for n in ('source.png','source.jpg','source.webp') if n in hashes]
    if len(sources)!=1 or set(hashes)!={sources[0],'scan.json','review.html'}: raise ValueError('Invalid evidence manifest entries')
    data={n:read_input(folder/n) for n in hashes}
    if any(digest(data[n])!=h for n,h in hashes.items()): raise ValueError('Evidence hash mismatch')
    scan=json.loads(data['scan.json']);validate_observations(scan)
    if digest(data[sources[0]])!=scan['source_sha256']: raise ValueError('Photo mismatch')
    # Use existing image validation on Mac when available; here verify dimensions with Pillow.
    from PIL import Image,ImageOps
    with Image.open(io.BytesIO(data[sources[0]])) as im:
        if im.width*im.height>24_000_000 or getattr(im,'n_frames',1)!=1: raise ValueError('Invalid photo size or animation')
        im.verify()
    # V17 records EXIF-transposed geometry but retains original source bytes.
    with Image.open(io.BytesIO(data[sources[0]])) as im:
        if ImageOps.exif_transpose(im).size!=(scan['width'],scan['height']): raise ValueError('Photo dimensions mismatch')
    return scan,data[sources[0]],sources[0],hashes,data

def review_html(result,blob):
    import base64
    from PIL import Image,ImageOps
    e=lambda x:html.escape(str(x),quote=True)
    with Image.open(io.BytesIO(blob)) as src: im=ImageOps.exif_transpose(src).convert('RGB')
    w,h=im.size
    parts=[]
    for r in result['rows']:
        l,t,rr,b=r['box']; crop=im.crop((max(0,int((l-.02)*w)),max(0,int((t-.02)*h)),min(w,int((rr+.02)*w)+1),min(h,int((b+.02)*h)+1)));crop.thumbnail((360,200)); f=io.BytesIO();crop.save(f,'JPEG')
        cand='; '.join(f"{a['name']} ({a['score']:.3f})" for a in r['candidates'])
        excl='; '.join(a['name'] for a in r['excluded_scope'])
        parts.append('<tr><td>'+e(r['id'])+'</td><td><img alt="Wycinek OCR" src="data:image/jpeg;base64,'+base64.b64encode(f.getvalue()).decode()+'"></td><td>'+e(r['status'])+'</td><td>'+e(cand)+'</td><td>'+e(excl)+'</td><td>'+e(' | '.join(o['text'] for o in r['observations']))+'</td></tr>')
    raw=''.join('<li>'+e(o['id'])+' '+e(o['text'])+' '+e(o['reason'])+'</li>' for o in result['unassigned'])
    return '<!doctype html><html lang="pl"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><meta http-equiv="Content-Security-Policy" content="default-src \'none\'; img-src data:; style-src \'unsafe-inline\'"><title>JARVIS V31</title><style>body{font:16px system-ui;margin:1rem}td,th{padding:.5rem;border-bottom:1px solid #bbb;text-align:left}img{max-width:180px}table{border-collapse:collapse}</style><h1>JARVIS V31 | Kandydaci</h1><p>Replay OCR, nie nowy skan. Pozycje tekstowe nie są liczbą aut. Brak zatwierdzenia wariantu i ceny.</p><table><tr><th>ID</th><th>Zdjęcie</th><th>Status</th><th>Kandydaci</th><th>Poza zakresem</th><th>OCR</th></tr>'+''.join(parts)+'</table><details><summary>Nieprzypisane odczyty</summary><ul>'+raw+'</ul></details></html>'

def execute(folder,catalog,out,regions=None,reference=None):
    out=Path(out)
    if out.exists(): raise FileExistsError(out)
    scan,blob,source,hashes,original=read_saved(folder)
    catbytes=read_input(catalog);cat=Catalog(catalog)
    rb=read_input(regions) if regions else None
    groups,unassigned=manual_regions(scan,json.loads(rb)) if rb else auto_regions(scan)
    result=report(cat,scan,groups,unassigned,'manual_regions' if rb else 'auto_text_regions')
    result['input_hashes']={'saved_evidence':hashes,'catalog':digest(catbytes),'regions':digest(rb) if rb else None}
    ref=read_input(reference) if reference else None
    if ref: result['input_hashes']['reference']=digest(ref)
    metrics=evaluate(result,json.loads(ref)) if ref else None
    out.parent.mkdir(parents=True,exist_ok=True)
    tmp=Path(tempfile.mkdtemp(prefix='.jarvis-v31-',dir=out.parent))
    try:
        (tmp/'report.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
        (tmp/'review.html').write_text(review_html(result,blob),encoding='utf-8')
        (tmp/source).write_bytes(blob)
        (tmp/'scan.json').write_bytes(original['scan.json'])
        (tmp/'original_review.html').write_bytes(original['review.html'])
        (tmp/'original_evidence_hashes.json').write_text(json.dumps(hashes,indent=2),encoding='utf-8')
        if rb: (tmp/'regions.json').write_bytes(rb)
        if ref:
            (tmp/'reference.json').write_bytes(ref); (tmp/'metrics.json').write_text(json.dumps(metrics,ensure_ascii=False,indent=2),encoding='utf-8')
        (tmp/'MANIFEST.sha256').write_text(''.join(f'{digest(p.read_bytes())}  {p.name}\n' for p in sorted(tmp.iterdir())),encoding='utf-8')
        if out.exists(): raise FileExistsError(out)
        tmp.rename(out)
    finally:
        if tmp.exists(): shutil.rmtree(tmp)
    return result

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--saved-scan',required=True,type=Path);p.add_argument('--catalog',required=True,type=Path);p.add_argument('--out',required=True,type=Path);p.add_argument('--regions',type=Path);p.add_argument('--reference',type=Path);a=p.parse_args()
    r=execute(a.saved_scan,a.catalog,a.out,a.regions,a.reference)
    print(json.dumps({'report':str(a.out/'report.json'),'text_regions':len(r['rows']),'unassigned':len(r['unassigned']),'physical_count_confirmed':False,'variant_confirmed':False,'pricing_approved':False},ensure_ascii=False))
if __name__=='__main__':main()
