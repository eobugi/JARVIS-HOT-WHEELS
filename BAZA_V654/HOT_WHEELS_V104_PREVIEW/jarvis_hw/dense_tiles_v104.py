"""Experimental dense full-photo OCR; reference labels used only for evaluation."""
import argparse, io, json, platform, subprocess, tempfile, shutil
from pathlib import Path
from PIL import Image, ImageOps, ImageFilter
from .workflow import read_saved, read_input, digest, review_html
from .transfer import encoded
from .evidence import FLAGS, validate_observations
from . import vision_capture_v53 as journal, vision_merge_v54 as merge, native_retry_v50, replay_v46, ranking_guard_v103 as guard, label_reference

NX, NY = 5, 4
VARIANTS = ('rgb', 'sharp')

def plan(scan):
    validate_observations(scan)
    w,h=scan['width'],scan['height']
    if min(w,h)<32 or w*h>24_000_000: raise ValueError('Unsupported image size')
    # Overlapping cells; no dependence on OCR or reference locations.
    tw,th=min(w,(w*34+99)//100),min(h,(h*40+99)//100)
    regions=[]
    for y in range(NY):
        for x in range(NX):
            l=round(x*(w-tw)/(NX-1)); t=round(y*(h-th)/(NY-1))
            regions.append(dict(id=f'T{y*NX+x+1:03d}',rect=[l,t,l+tw,t+th]))
    return dict(schema='jarvis-dense-tiles-v104',source_sha256=scan['source_sha256'],scan_sha256=digest(encoded(scan)),width=w,height=h,regions=regions,**FLAGS)

def render(scan,blob,out):
    if digest(blob)!=scan['source_sha256']: raise ValueError('Photo mismatch')
    p=plan(scan);out=Path(out)
    if out.exists():raise FileExistsError(out)
    with Image.open(io.BytesIO(blob)) as src:
        if src.width*src.height>24_000_000 or getattr(src,'n_frames',1)!=1:raise ValueError('Invalid photo')
        im=ImageOps.exif_transpose(src).convert('RGB')
    if im.size!=(p['width'],p['height']):raise ValueError('Dimensions mismatch')
    out.parent.mkdir(parents=True,exist_ok=True);tmp=Path(tempfile.mkdtemp(dir=out.parent));files=[]
    try:
        for r in p['regions']:
            crop=im.crop(r['rect']);factor=min(3,2000/max(crop.size));crop=crop.resize(tuple(max(1,round(n*factor)) for n in crop.size),Image.Resampling.LANCZOS)
            sharp=ImageOps.autocontrast(ImageOps.grayscale(crop),cutoff=1).filter(ImageFilter.UnsharpMask(radius=1.5,percent=125,threshold=3))
            for v,img in zip(VARIANTS,(crop,sharp)):
                n=r['id']+'_'+v+'.png';img.save(tmp/n);files.append(dict(file=n,region=r['id'],variant=v,sha256=digest((tmp/n).read_bytes()),size=list(img.size)))
        p['files']=files;(tmp/'plan.json').write_bytes(encoded(p));tmp.rename(out)
    finally:
        if tmp.exists():shutil.rmtree(tmp)
    return p

def verify(scan,folder):
    folder=Path(folder);p=json.loads(read_input(folder/'plan.json'));base=plan(scan)
    if any(p.get(k)!=v for k,v in base.items()):raise ValueError('Plan mismatch')
    expected=[(r['id']+'_'+v+'.png',r['id'],v) for r in base['regions'] for v in VARIANTS]
    if [(f['file'],f['region'],f['variant']) for f in p['files']]!=expected:raise ValueError('Tile membership mismatch')
    for f in p['files']:
        if digest(read_input(folder/f['file']))!=f['sha256']:raise ValueError('Tile hash mismatch')
    return p

def collect(scan,folder,swift,raw,runner=None):
    p=verify(scan,folder);raw=Path(raw);swift=Path(swift).resolve();native=runner is None
    if native:
        expected=(Path(__file__).resolve().parents[2]/'JARVIS_HOT_WHEELS_RESEARCH_V24_PREVIEW/preview_v16/vision_boxes.swift').resolve()
        if platform.system()!='Darwin' or swift!=expected:raise ValueError('Bundled macOS Vision required')
        def runner(paths):return subprocess.run(['/usr/bin/swift',str(swift),*paths],capture_output=True,check=True,timeout=240).stdout
    if raw.is_symlink():raise ValueError('Symlink journal')
    raw.mkdir(parents=True,exist_ok=True)
    ident=dict(schema='jarvis-dense-journal-v104',plan_sha256=digest(encoded(p)),swift_sha256=digest(read_input(swift)),native_execution_claim=native,batch_size=10)
    meta=raw/'session.json'
    if meta.exists():
        if json.loads(read_input(meta))!=ident:raise ValueError('Journal mismatch')
    else:journal.atomic_new(meta,encoded(ident))
    results=[];batches=[]
    for i in range(0,len(p['files']),10):
        names=[f['file'] for f in p['files'][i:i+10]];file=raw/f'batch_{i:04d}.json';check=file.with_suffix('.sha256')
        if file.exists():
            data=read_input(file)
            if read_input(check).decode()!=digest(data):raise ValueError('Batch hash mismatch')
        else:
            if check.exists():raise ValueError('Orphan checksum')
            data=runner([str(Path(folder).resolve()/n) for n in names]);journal.atomic_new(file,data);journal.atomic_new(check,digest(data).encode())
        results.extend(journal.parse(data,names));batches.append(dict(file=file.name,sha256=digest(data)))
    return p,results,dict(identity=ident,batches=batches)

def combine(scan,p,results,prior=None):
    dense,stats=merge.merge(scan,p,results)
    extra=[dict(o,tile='retry:dense:'+o['tile'].removeprefix('retry:')) for o in dense['observations'][len(scan['observations']):]]
    if prior is not None:
        if prior['source_sha256']!=scan['source_sha256'] or prior['observations'][:len(scan['observations'])]!=scan['observations']:raise ValueError('Prior scan mismatch')
    combined=dict(scan,observations=(prior or scan)['observations']+extra);validate_observations(combined)
    return combined,stats

def execute(saved,catalog,swift,session,crops,receipt,reference=None,runner=None):
    scan,blob,*_=read_saved(saved);session=Path(session)
    if session.is_symlink():raise ValueError('Symlink session')
    session.mkdir(parents=True,exist_ok=True)
    out=session/'comparison'
    if out.exists():raise FileExistsError(out)
    ref=json.loads(read_input(reference)) if reference else None
    if ref:label_reference.validate(ref,scan,blob)
    prior,_=merge.verify_receipt(scan,native_retry_v50.verify(scan,crops),json.loads(read_input(receipt)))
    if not (session/'tiles').exists():render(scan,blob,session/'tiles')
    p,results,proof=collect(scan,session/'tiles',swift,session/'raw',runner)
    combined,stats=combine(scan,p,results,prior)
    cat,*b=replay_v46.run(scan,catalog);_,*a=replay_v46.run(prior,catalog);_,*c=replay_v46.run(combined,catalog)
    baseline=guard.rerank(b[-1],a[-1]);candidate=guard.rerank(b[-1],c[-1])
    summary=dict(schema='jarvis-dense-comparison-v104',source_sha256=scan['source_sha256'],catalog_sha256=digest(read_input(catalog)),prior_receipt_sha256=digest(read_input(receipt)),reference_sha256=digest(read_input(reference)) if reference else None,tiles=len(p['files']),stats=stats,proof=proof,automatic_promotion=False,independence_verified=False,**FLAGS)
    if ref:
        summary.update(before=guard.evaluate(baseline,ref,cat),after=guard.evaluate(candidate,ref,cat))
    tmp=Path(tempfile.mkdtemp(dir=session))
    try:
        for n,d in [('comparison',summary),('baseline',baseline),('report',candidate),('merged_scan',combined),('raw_results',results)]: (tmp/(n+'.json')).write_bytes(encoded(d))
        (tmp/'review.html').write_text(review_html(candidate,blob).replace('JARVIS V31','JARVIS V104'),encoding='utf-8')
        (tmp/'MANIFEST.sha256').write_text(''.join(f'{digest(f.read_bytes())}  {f.name}\n' for f in sorted(tmp.iterdir())))
        tmp.rename(out)
    finally:
        if tmp.exists():shutil.rmtree(tmp)
    return summary

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    for n in ('saved-scan','catalog','swift','session','crops','receipt'):ap.add_argument('--'+n,required=True)
    ap.add_argument('--reference');a=ap.parse_args();r=execute(a.saved_scan,a.catalog,a.swift,a.session,a.crops,a.receipt,a.reference)
    print(json.dumps({k:(v['summary'] if k in ('before','after') else {x:y for x,y in v.items() if x!='audit'} if k=='stats' else v) for k,v in r.items() if k!='proof'},ensure_ascii=False,indent=2))
if __name__=='__main__':main()
