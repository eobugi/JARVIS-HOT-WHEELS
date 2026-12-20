"""V405-409: prospective offline OCR preparation, bound replay and blind label scoring.
Human label boxes and automatic tiles are deliberately separate. Never approve models.
"""
import argparse, io, json, math, os, platform, subprocess
from pathlib import Path
from PIL import Image, ImageOps, ImageFilter
from . import apple_panel_v404 as panel, apple_review_v399 as apple
from .collection_ocr_v314 import tiles
from .geometry import checked
from .rank import Catalog, identity_tokens
from .evidence import FLAGS
from .workflow import read_input, digest
from .transfer import encoded, write_new, hash_ok
from .monitor_config_v140 import private_dir

SCHEMA='jarvis-apple-input-v409'

def sha(obj): return digest(encoded(obj))
def load(path): return json.loads(read_input(path))

def freeze(root):
    p=panel.freeze(root)
    if panel.APP+'/jarvis_hw/apple_holdout_v409.py' not in p['freeze']['files']:
        raise ValueError('New pipeline not frozen')
    return p

def verify_protocol(root,p,expected):
    root=Path(root).resolve()
    if p.get('schema')!='jarvis-apple-holdout-v404' or sha(p)!=expected or sha(p['freeze'])!=p['freeze_sha256']:
        raise ValueError('Protocol mismatch')
    files=p['freeze']['files']
    # The executable package, catalogue and native runner must actually be frozen.
    if Path(__file__).resolve().parent != root/panel.APP/'jarvis_hw':raise ValueError('Imported package is not frozen root')
    required={str(x.relative_to(root)) for x in (root/panel.APP/'jarvis_hw').glob('*.py')} | {panel.CAT,panel.SWIFT,panel.REF}
    if not required<=set(files):raise ValueError('Incomplete frozen code')
    for name,h in files.items():
        path=root/name
        if not path.resolve().is_relative_to(root) or digest(read_input(path))!=h:raise ValueError('Frozen input changed')
    return root

def pixel_box(box,w,h):
    a,b,c,d=box
    out=[math.floor(a*w),math.floor(b*h),math.ceil(c*w),math.ceil(d*h)]
    if not (0<=out[0]<out[2]<=w and 0<=out[1]<out[3]<=h):raise ValueError('Invalid pixel box')
    return out

# V405: automatic deterministic cropping from human geometry; overlapping grid
# is an exploratory scan, not an automatically detected label or physical count.
def profile_image(im,box,profile):
    crop=ImageOps.grayscale(im.crop(tuple(box)))
    scale=min(2 if profile=='tile' else 4,1600/max(crop.size))
    crop=crop.resize(tuple(max(1,round(n*scale)) for n in crop.size),Image.Resampling.LANCZOS)
    crop=ImageOps.autocontrast(crop,cutoff=1)
    if profile=='invert':crop=ImageOps.invert(crop)
    elif profile=='sharp':crop=crop.filter(ImageFilter.UnsharpMask(radius=2,percent=180,threshold=2))
    elif profile=='threshold':crop=crop.point(lambda v:255 if v>=140 else 0)
    elif profile not in ('gray','tile'):raise ValueError('Unknown profile')
    return ImageOps.expand(crop,border=12,fill=255)

def prepare(root,protocol,expected,photo,ref,out):
    root=verify_protocol(root,protocol,expected)
    blob=read_input(photo)
    receipt=panel.intake(root,protocol,expected,photo,ref)
    if digest(blob)!=receipt['receipt']['photo_sha256']:raise ValueError('Photo changed')
    regions=checked(ref['regions'])
    if len(regions)>99:raise ValueError('Maximum 99 reference regions per photo')
    with Image.open(io.BytesIO(blob)) as src:
        if src.width*src.height>24_000_000 or getattr(src,'n_frames',1)!=1:raise ValueError('Unsupported image')
        im=ImageOps.exif_transpose(src).convert('RGB')
    if list(im.size)!=[ref['width'],ref['height']] or min(im.size)<2:raise ValueError('Geometry mismatch')
    out=Path(out);private_dir(out.parent);out.mkdir(mode=0o700)
    jobs=[];mapping=[]
    for i,r in enumerate(regions,1):
        box=pixel_box(r['box'],*im.size)
        mapping.append(dict(index=i,id=r['id'],box=box))
        jobs.extend((f'crop{i:02d}_{p}',box,p) for p in apple.PROFILES)
    jobs.extend((f'tile{i:02d}',list(b),'tile') for i,b in enumerate(tiles(im.size),1))
    rows=[]
    for ident,box,p in jobs:
        image=profile_image(im,box,p);buf=io.BytesIO();image.save(buf,'PNG');data=buf.getvalue()
        with os.fdopen(os.open(out/(ident+'.png'),os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600),'wb') as f:f.write(data)
        rows.append(dict(id=ident,box=box,profile=p,image_sha256=digest(data),source_sha256=digest(blob),size=list(image.size)))
    m=dict(schema=SCHEMA,protocol_sha256=expected,reference_sha256=sha(ref),source_sha256=digest(blob),catalog_sha256=protocol['freeze']['files'][panel.CAT],size=list(im.size),regions=mapping,reads=rows,manual_geometry=True,automatic_label_detection=False,**FLAGS)
    # V406: marker written last; no labels or source photo copied to OCR input.
    write_new(out/'input.json',m);return m

def verify_input(root,p,expected,folder,m,manifest_hash):
    root=verify_protocol(root,p,expected);folder=private_dir(folder)
    if m.get('schema')!=SCHEMA or sha(m)!=manifest_hash or load(folder/'input.json')!=m or m['protocol_sha256']!=expected or m['catalog_sha256']!=p['freeze']['files'][panel.CAT]:raise ValueError('Input manifest mismatch')
    if not all(hash_ok(m[k]) for k in ('reference_sha256','source_sha256')) or any(m.get(k) is not False for k in FLAGS):raise ValueError('Invalid input flags')
    w,h=m['size']
    if type(w) is not int or type(h) is not int or min(w,h)<2 or w*h>24_000_000:raise ValueError('Input size')
    regions=m['regions']
    if len(regions)>99 or len({r['id'] for r in regions})!=len(regions):raise ValueError('Region mismatch')
    jobs={}
    for i,r in enumerate(regions,1):
        b=r['box']
        if r['index']!=i or not isinstance(r['id'],str) or not r['id'] or len(b)!=4 or any(type(x) is not int for x in b) or not(0<=b[0]<b[2]<=w and 0<=b[1]<b[3]<=h):raise ValueError('Invalid region binding')
        for profile in apple.PROFILES:jobs[f'crop{i:02d}_{profile}']=(b,profile)
    jobs.update({f'tile{i:02d}':(list(b),'tile') for i,b in enumerate(tiles((w,h)),1)})
    if len(m['reads'])!=len(jobs) or {r['id'] for r in m['reads']}!=set(jobs):raise ValueError('Incomplete image set')
    if {x.name for x in folder.iterdir()}!={'input.json'}|{name+'.png' for name in jobs}:raise ValueError('Unexpected bundle files')
    for r in m['reads']:
        if (r['box'],r['profile'])!=jobs[r['id']] or r['source_sha256']!=m['source_sha256']:raise ValueError('Image geometry mismatch')
        data=read_input(folder/(r['id']+'.png'))
        if digest(data)!=r['image_sha256']:raise ValueError('Image hash mismatch')
        with Image.open(io.BytesIO(data)) as im:
            if im.format!='PNG' or list(im.size)!=r['size'] or im.mode!='L' or max(im.size)>1624:raise ValueError('Image format mismatch')
            im.verify()
    return root

# V407: exact filename binding, explicit errors and missing reads are rejected.
def import_batch(root,p,expected,folder,m,manifest_hash,raw):
    verify_input(root,p,expected,folder,m,manifest_hash)
    names={r['id']+'.png' for r in m['reads']}
    if not isinstance(raw,list) or len(raw)!=len(names):raise ValueError('Incomplete OCR batch')
    seen=set();crops=[];sweep=[]
    for r in raw:
        if not isinstance(r,dict) or set(r)!={'file','lines'} or not isinstance(r['file'],str) or r['file'] not in names or r['file'] in seen:raise ValueError('Invalid, duplicate or failed OCR read')
        seen.add(r['file']);lines=r['lines']
        if not isinstance(lines,list) or len(lines)>100:raise ValueError('Invalid OCR lines')
        for l in lines:
            if not isinstance(l,dict) or set(l)!={'text','confidence'} or not isinstance(l['text'],str) or not 1<=len(l['text'])<=1000 or type(l['confidence']) not in (int,float) or not 0<=l['confidence']<=1:raise ValueError('Invalid OCR line')
        (crops if r['file'].startswith('crop') else sweep).append(r)
    frozen=dict(schema='jarvis-collection-ocr-v314',reads=[r for r in m['reads'] if r['profile']!='tile'])
    groups=apple.import_reads(crops,frozen,folder) if crops else {}
    return groups,sorted(sweep,key=lambda r:r['file'])

def native_read(root,p,expected,folder,m,manifest_hash):
    root=verify_input(root,p,expected,folder,m,manifest_hash)
    if platform.system()!='Darwin' or platform.machine()!='arm64':raise RuntimeError('Native Apple Silicon macOS required')
    # Local Vision only, no service credentials. Bounded execution; no shell.
    paths=[str((Path(folder)/r['id']).with_suffix('.png').resolve()) for r in m['reads']]
    result=subprocess.run(['/usr/bin/swift',str(root/panel.SWIFT),*paths],capture_output=True,check=True,timeout=300)
    if len(result.stdout)>30_000_000:raise ValueError('OCR output too large')
    raw=json.loads(result.stdout);import_batch(root,p,expected,folder,m,manifest_hash,raw)
    # File hashes checked before and after; no authenticated hardware attestation.
    return raw

# V408: predictions use only geometry and OCR, never reference names.
def predict(root,p,expected,folder,m,manifest_hash,raw):
    groups,sweep=import_batch(root,p,expected,folder,m,manifest_hash,raw)
    index=apple.Index(Catalog(Path(root)/panel.CAT))
    rows=[dict(index=r['index'],id=r['id'],**apple.review(index,groups[r['index']])) for r in m['regions']]
    return dict(schema='jarvis-apple-prediction-v409',input_sha256=manifest_hash,protocol_sha256=expected,raw_sha256=sha(raw),rows=rows,tile_reads=sweep,native_origin_attested=False,independence_verified=False,confirmed=False,**FLAGS)

def equal_name(a,b):
    if not a or not b:return False
    aa,bb=identity_tokens(a),identity_tokens(b)
    if apple.full_year(aa) and apple.full_year(bb) and aa[0]!=bb[0]:return False
    return bool(aa and bb and apple.signature(a)==apple.signature(b))

def evaluate(root,p,expected,folder,m,manifest_hash,raw,pred,pred_hash,photo,ref):
    if sha(pred)!=pred_hash:raise ValueError('Prediction hash mismatch')
    if predict(root,p,expected,folder,m,manifest_hash,raw)!=pred:raise ValueError('Prediction replay mismatch')
    receipt=panel.intake(root,p,expected,photo,ref)
    if sha(ref)!=m['reference_sha256'] or receipt['receipt']['photo_sha256']!=m['source_sha256']:raise ValueError('Reference changed after freeze')
    regions=checked(ref['regions'])
    if [dict(index=i,id=r['id'],box=pixel_box(r['box'],*m['size'])) for i,r in enumerate(regions,1)]!=m['regions']:raise ValueError('Reference geometry mismatch')
    details=[]
    for r,v in zip(regions,pred['rows']):
        label=r['expected'];top=v['preferred_review_name'];names=[c['name'] for c in v['candidates']]
        details.append(dict(id=r['id'],expected=label,preferred=top,known=label is not None,correct=equal_name(top,label) if label else None,candidate_found=any(equal_name(n,label) for n in names) if label else None,top3_found=any(equal_name(n,label) for n in names[:3]) if label else None))
    known=[r for r in details if r['known']];n=len(known)
    metrics=dict(regions=len(details),known=n,unknown=len(details)-n,preferred_correct=sum(r['correct'] is True for r in known),preferred_wrong=sum(bool(r['preferred']) and not r['correct'] for r in known),abstained=sum(not r['preferred'] for r in known),candidate_found=sum(r['candidate_found'] is True for r in known),top3_found=sum(r['top3_found'] is True for r in known),unknown_with_preference=sum(bool(r['preferred']) for r in details if not r['known']))
    metrics['candidate_recall']=metrics['candidate_found']/n if n else None
    metrics['preferred_precision']=metrics['preferred_correct']/(metrics['preferred_correct']+metrics['preferred_wrong']) if metrics['preferred_correct']+metrics['preferred_wrong'] else None
    return dict(schema='jarvis-apple-evaluation-v409',metrics=metrics,details=details,receipt=receipt,prediction_sha256=pred_hash,reference_sha256=sha(ref),manual_geometry=True,automatic_detection_measured=False,independence_verified=False,native_origin_attested=False,confirmed=False,**FLAGS)

# V409: local commands, new outputs in private directories, hashes printed.
def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__);sub=parser.add_subparsers(dest='cmd',required=True)
    f=sub.add_parser('freeze');f.add_argument('root');f.add_argument('--out',required=True)
    for cmd in ('prepare','native','predict','evaluate'):
        a=sub.add_parser(cmd)
        for name in ('root','protocol','expected'):a.add_argument(name)
        if cmd in ('prepare','evaluate'):
            a.add_argument('photo');a.add_argument('reference')
        if cmd!='prepare':
            a.add_argument('folder');a.add_argument('manifest_hash')
        if cmd in ('predict','evaluate'):a.add_argument('raw')
        if cmd=='evaluate':a.add_argument('prediction');a.add_argument('prediction_hash')
        a.add_argument('--out',required=True)
    a=parser.parse_args(argv);private_dir(Path(a.out).parent)
    if Path(a.out).exists():raise FileExistsError(a.out)
    if a.cmd=='freeze':r=freeze(a.root)
    else:
        p=load(a.protocol);args=(a.root,p,a.expected)
        if a.cmd=='prepare':
            r=prepare(*args,a.photo,load(a.reference),a.out);print(sha(r));return
        args+= (a.folder,load(Path(a.folder)/'input.json'),a.manifest_hash)
        if a.cmd=='native':r=native_read(*args)
        elif a.cmd=='predict':r=predict(*args,load(a.raw))
        else:r=evaluate(*args,load(a.raw),load(a.prediction),a.prediction_hash,a.photo,load(a.reference))
    write_new(a.out,r);print(sha(r))
if __name__=='__main__':main()
