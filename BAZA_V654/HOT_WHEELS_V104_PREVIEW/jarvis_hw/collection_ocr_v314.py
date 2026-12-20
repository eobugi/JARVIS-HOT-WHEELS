"""Offline collection OCR development workflow; candidates only, no stock or price approval."""
import argparse, hashlib, io, json, os, subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from PIL import Image, ImageOps, ImageFilter
from .rank import Catalog, key
from .rescue import Rescue
from .tesseract_v116 import decode_tsv
from .evidence import FLAGS

def sha(data): return hashlib.sha256(data).hexdigest()

# V310: deterministic overlapping tiles, including edge pixels.
def tiles(size):
    w,h=size
    if min(w,h)<2: raise ValueError('image too small')
    return [(x,y,r,b) for y,b in [(0,(h*3+3)//4),(h//4,h)] for x,r in [(0,(w*3+3)//4),(w//4,w)]]

# V311: preprocessing profiles preserve geometry, without model-specific tuning.
def prepare(image,box,profile):
    x,y,r,b=box
    if not(0<=x<r<=image.width and 0<=y<b<=image.height): raise ValueError('invalid crop')
    a=ImageOps.grayscale(image.crop(box)); scale=2 if profile=='tile' else 4
    a=a.resize((a.width*scale,a.height*scale),Image.Resampling.LANCZOS)
    a=ImageOps.autocontrast(a,cutoff=1)
    if profile=='sharp': a=a.filter(ImageFilter.UnsharpMask(radius=2,percent=180,threshold=2))
    elif profile=='threshold': a=a.point(lambda v: 255 if v>=140 else 0)
    elif profile=='invert': a=ImageOps.invert(a)
    elif profile not in ('gray','tile'): raise ValueError('unknown profile')
    return ImageOps.expand(a,border=12,fill=255)

# V312: execute, retain raw OCR and map boxes back to source coordinates.
def read_job(job,root,exe):
    ident,blob,box,profile=job
    with Image.open(io.BytesIO(blob)) as im:
        image=prepare(im,box,profile); w,h=im.size
    path=root/(ident+'.png'); image.save(path)
    psm=11 if profile=='tile' else 7
    r=subprocess.run([exe,str(path),'stdout','-l','eng','--psm',str(psm),'tsv'],capture_output=True,check=True,timeout=30,env=dict(os.environ,OMP_THREAD_LIMIT='1'))
    (root/(ident+'.tsv')).write_bytes(r.stdout)
    (root/(ident+'.stderr')).write_bytes(r.stderr)
    lines=decode_tsv(r.stdout,[{'file':path.name,'size':list(image.size)}])[0]['lines']
    x,y,right,bottom=box; sx=(right-x)/(image.width-24); sy=(bottom-y)/(image.height-24)
    out=[]
    for i,line in enumerate(lines):
        a,b,c,d=line['box']; z=[max(x,x+(a*image.width-12)*sx)/w,max(y,y+(b*image.height-12)*sy)/h,min(right,x+(c*image.width-12)*sx)/w,min(bottom,y+(d*image.height-12)*sy)/h]
        if z[0]<z[2] and z[1]<z[3]: out.append(dict(line,box=z,id=f'{ident}_{i}',tile=ident))
    return dict(id=ident,source_sha256=sha(blob),box=list(box),profile=profile,psm=psm,raw_sha256=sha(r.stdout),image_sha256=sha(path.read_bytes()),lines=out)

# V313: reuse existing ranking, do not add scores from correlated profiles.
def suggest(rescue,reads):
    by_name={}; excluded={}
    for read in reads:
        result=rescue.combine(read['lines'])
        for dest,bucket in ((by_name,'candidates'),(excluded,'excluded_scope')):
            for candidate in result[bucket]:
                k=key(candidate['name']); obj=dest.setdefault(k,dict(name=candidate['name'],score=0,reads=[],sources=candidate['sources'],scope_evidence=candidate['scope_evidence']))
                obj['score']=max(obj['score'],candidate['score']);obj['reads'].append(dict(read=read['id'],score=candidate['score'],evidence=candidate['evidence']))
    ordered=lambda x:sorted(x.values(),key=lambda z:(-z['score'],z['name']))
    cs,ex=ordered(by_name),ordered(excluded)
    status='no_candidate' if not cs else 'manual_review_only'
    if ex and (not cs or ex[0]['score']>=cs[0]['score']-.025): status='scope_review'
    return dict(candidates=cs[:8],excluded_scope=ex[:3],status=status,confirmed=False,**FLAGS)

# V314: separate manual crop comparison from automatic tile sweep.
def run(photos,reference,catalog,out,exe='tesseract',workers=4):
    out=Path(out);out.mkdir(parents=True,exist_ok=False)
    files=sorted(Path(photos).glob('*.webp')); blobs=[p.read_bytes() for p in files]
    if not files: raise ValueError('no photos')
    refs=json.loads(Path(reference).read_text()); jobs=[]; groups={}
    for i,blob in enumerate(blobs,1):
        with Image.open(io.BytesIO(blob)) as im: boxes=tiles(im.size)
        for j,box in enumerate(boxes):
            ident=f'photo{i:02d}_tile{j}';jobs.append((ident,blob,box,'tile'))
    for i,r in enumerate(refs,1):
        ids=[]
        for profile in ('gray','sharp','threshold','invert'):
            ident=f'crop{i:02d}_{profile}';jobs.append((ident,blobs[r['photo']-1],r['box'],profile));ids.append(ident)
        groups[i]=ids
    engine=subprocess.run([exe,'--version'],capture_output=True,check=True,timeout=10).stdout.decode().splitlines()[0]
    with ThreadPoolExecutor(max_workers=workers) as pool: reads=list(pool.map(lambda j:read_job(j,out,exe),jobs))
    by_id={r['id']:r for r in reads}; rescue=Rescue(Catalog(catalog)); manual=[]; auto=[]
    for i,ref in enumerate(refs,1):
        result=suggest(rescue,[by_id[k] for k in groups[i]])
        names=[key(z['name']) for z in result['candidates']]; expected=key(ref['manual_reference']); base=ref['result']['candidates']
        manual.append(dict(index=i,photo=ref['photo'],reference=ref['manual_reference'],baseline_top=base[0]['name'] if base else None,baseline_correct=bool(base and key(base[0]['name'])==expected),top_correct=bool(names and names[0]==expected),top8_correct=expected in names,**result))
    for r in reads:
        if r['profile']!='tile': continue
        for line in r['lines']:
            result=suggest(rescue,[dict(r,lines=[line])])
            if result['candidates']:auto.append(dict(read=r['id'],line=line,**result))
    report=dict(schema='jarvis-collection-ocr-v314',engine=engine,catalog_sha256=sha(Path(catalog).read_bytes()),reference_sha256=sha(Path(reference).read_bytes()),photos=[dict(name=p.name,sha256=sha(b)) for p,b in zip(files,blobs)],reads=reads,manual=manual,automatic=auto,metrics=dict(crops=len(manual),baseline_top1=sum(r['baseline_correct'] for r in manual),top1=sum(r['top_correct'] for r in manual),top8=sum(r['top8_correct'] for r in manual),wrong_top1=sum(bool(r['candidates']) and not r['top_correct'] for r in manual),abstained=sum(not r['candidates'] for r in manual),automatic_candidate_lines=len(auto)),independent_holdout=False,apple_vision=False,**FLAGS)
    (out/'report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2));return report['metrics']

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('photos');p.add_argument('reference');p.add_argument('catalog');p.add_argument('out');p.add_argument('--exe',default='tesseract');p.add_argument('--workers',type=int,choices=range(1,5),default=4);a=p.parse_args();print(json.dumps(run(a.photos,a.reference,a.catalog,a.out,a.exe,a.workers),indent=2))
