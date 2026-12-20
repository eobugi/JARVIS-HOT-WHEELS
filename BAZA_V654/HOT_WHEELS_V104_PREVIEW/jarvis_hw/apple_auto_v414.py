"""V410-414: blind automatic OCR text-region proposals, not physical car detection."""
import argparse, io, json, os, platform, subprocess
from pathlib import Path
from PIL import Image, ImageOps
from . import apple_holdout_v409 as old, apple_panel_v404 as panel, apple_review_v399 as apple
from . import holdout_protocol_v110 as holdout
from .collection_ocr_v314 import tiles
from .evidence import FLAGS, box_valid
from .geometry import checked
from .rank import Catalog
from .transfer import encoded, write_new, hash_ok
from .workflow import digest, read_input
from .monitor_config_v140 import private_dir
from .vision_geometry_v52 import normalize

SWIFT='JARVIS_HOT_WHEELS_RESEARCH_V24_PREVIEW/preview_v16/vision_boxes.swift'
SCHEMA='jarvis-apple-auto-v414'
sha=old.sha
load=old.load

# V410: frozen geometry-aware native runner, blind image preparation.
def freeze(root):
    p=old.freeze(root)
    p['freeze']['files'][SWIFT]=digest(read_input(Path(root)/SWIFT))
    p['freeze_sha256']=sha(p['freeze'])
    p['automatic_protocol']='V414: full image + overlapping tiles, catalog-supported text regions, IoU>=0.30; no physical count.'
    return p

def verify_protocol(root,p,expected):
    root=old.verify_protocol(root,p,expected)
    if SWIFT not in p['freeze']['files'] or not p.get('automatic_protocol'):raise ValueError('Geometry runner not frozen')
    return root

def photo_image(blob,p):
    f=p['freeze'];h=digest(blob)
    if h in set(f['known'])|holdout.known_hashes():raise ValueError('Known development image')
    fp=holdout.fingerprints(blob)
    if any((a^b).bit_count()<=f['near_distance'] for a in fp for vals in f['fingerprints'].values() for b in vals):raise ValueError('Possible reused development image')
    with Image.open(io.BytesIO(blob)) as src:
        if src.width*src.height>24_000_000 or getattr(src,'n_frames',1)!=1:raise ValueError('Unsupported image')
        im=ImageOps.exif_transpose(src).convert('RGB')
    if min(im.size)<2:raise ValueError('Image too small')
    return im

def jobs(size):
    w,h=size
    return {'full':[0,0,w,h],**{f'tile{i:02d}':list(b) for i,b in enumerate(tiles(size),1)}}

def image_size(box):
    w,h=box[2]-box[0],box[3]-box[1];s=min(2,1600/max(w,h))
    return [max(1,round(w*s))+24,max(1,round(h*s))+24]

def prepare(root,p,expected,photo,out):
    root=verify_protocol(root,p,expected);blob=read_input(photo);im=photo_image(blob,p)
    out=Path(out);private_dir(out.parent);out.mkdir(mode=0o700)
    rows=[]
    for ident,box in jobs(im.size).items():
        buf=io.BytesIO();old.profile_image(im,box,'tile').save(buf,'PNG');data=buf.getvalue()
        with os.fdopen(os.open(out/(ident+'.png'),os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600),'wb') as f:f.write(data)
        rows.append(dict(id=ident,box=box,size=image_size(box),image_sha256=digest(data)))
    m=dict(schema=SCHEMA,protocol_sha256=expected,source_sha256=digest(blob),size=list(im.size),reads=rows,manual_geometry=False,**FLAGS)
    write_new(out/'input.json',m);return m

def verify_input(root,p,expected,folder,m,mh):
    root=verify_protocol(root,p,expected);folder=private_dir(folder)
    if m.get('schema')!=SCHEMA or sha(m)!=mh or load(folder/'input.json')!=m or m['protocol_sha256']!=expected or not hash_ok(m['source_sha256']) or m.get('manual_geometry') is not False or any(m.get(k) is not False for k in FLAGS):raise ValueError('Manifest mismatch')
    w,h=m['size']
    if type(w) is not int or type(h) is not int or min(w,h)<2 or w*h>24_000_000:raise ValueError('Input size')
    expected_jobs=jobs((w,h))
    if len(m['reads'])!=len(expected_jobs) or {r['id'] for r in m['reads']}!=set(expected_jobs):raise ValueError('Incomplete image set')
    if {x.name for x in folder.iterdir()}!={'input.json'}|{x+'.png' for x in expected_jobs}:raise ValueError('Unexpected bundle files')
    for r in m['reads']:
        if r['box']!=expected_jobs[r['id']] or r['size']!=image_size(r['box']):raise ValueError('Image geometry mismatch')
        data=read_input(folder/(r['id']+'.png'))
        if digest(data)!=r['image_sha256']:raise ValueError('Image hash mismatch')
        with Image.open(io.BytesIO(data)) as im:
            if im.format!='PNG' or im.mode!='L' or list(im.size)!=r['size']:raise ValueError('Image format mismatch')
            im.verify()
    return root

# V411: invert actual resize and 12-pixel padding, not the nominal scale.
def project(box,row,size):
    b,state=normalize(box)
    if b is None:raise ValueError('Invalid native coordinates: '+state)
    iw,ih=row['size'];x,y,r,d=row['box'];w,h=size
    a,t,c,e=[b[0]*iw-12,b[1]*ih-12,b[2]*iw-12,b[3]*ih-12]
    cl=[max(0,a),max(0,t),min(iw-24,c),min(ih-24,e)]
    if cl[0]>=cl[2] or cl[1]>=cl[3]:return None,'padding_only'
    if (cl[2]-cl[0])*(cl[3]-cl[1])/((c-a)*(e-t))<.8:return None,'padding_overlap'
    out=[(x+cl[0]*(r-x)/(iw-24))/w,(y+cl[1]*(d-y)/(ih-24))/h,(x+cl[2]*(r-x)/(iw-24))/w,(y+cl[3]*(d-y)/(ih-24))/h]
    out=[max(0,min(1,v)) for v in out]
    if not box_valid(out):raise ValueError('Projected geometry invalid')
    return out, 'clipped' if cl!=[a,t,c,e] or state=='clipped' else 'unchanged'

def import_batch(root,p,expected,folder,m,mh,raw):
    verify_input(root,p,expected,folder,m,mh)
    names={r['id']+'.png':r for r in m['reads']}
    if not isinstance(raw,list) or len(raw)!=len(names):raise ValueError('Incomplete OCR batch')
    seen=set();obs=[];excluded=[]
    for read in raw:
        if not isinstance(read,dict) or set(read)!={'file','lines'} or not isinstance(read['file'],str) or read['file'] not in names or read['file'] in seen:raise ValueError('Invalid or failed OCR read')
        name=read['file'];seen.add(name);lines=read['lines'];row=names[name]
        if not isinstance(lines,list) or len(lines)>1000:raise ValueError('Invalid OCR lines')
        for i,l in enumerate(lines):
            if not isinstance(l,dict) or set(l)!={'text','confidence','box'} or not isinstance(l['text'],str) or not 1<=len(l['text'])<=1000 or type(l['confidence']) not in (int,float) or not 0<=l['confidence']<=1:raise ValueError('Invalid OCR line')
            b,state=project(l['box'],row,m['size']);v=dict(id=f'{row["id"]}:{i}',tile=row['id'],text=l['text'],confidence=l['confidence'],native_box=l['box'],box=b,geometry=state)
            (obs if b is not None else excluded).append(v)
    return sorted(obs,key=lambda v:v['id']),sorted(excluded,key=lambda v:v['id'])

def native_read(root,p,expected,folder,m,mh):
    root=verify_input(root,p,expected,folder,m,mh)
    if platform.system()!='Darwin' or platform.machine()!='arm64':raise RuntimeError('Native Apple Silicon macOS required')
    paths=[str((Path(folder)/(r['id']+'.png')).resolve()) for r in m['reads']]
    r=subprocess.run(['/usr/bin/swift',str(root/SWIFT),*paths],capture_output=True,check=True,timeout=300)
    if len(r.stdout)>30_000_000:raise ValueError('OCR output too large')
    raw=json.loads(r.stdout);import_batch(root,p,expected,folder,m,mh,raw);return raw

# V412: complete-link spatial grouping; never merge different positions just because names match.
def area(b):return (b[2]-b[0])*(b[3]-b[1])
def intersection(a,b):return max(0,min(a[2],b[2])-max(a[0],b[0]))*max(0,min(a[3],b[3])-max(a[1],b[1]))
def iou(a,b):
    i=intersection(a,b);return i/(area(a)+area(b)-i)

def compatible(a,b):
    if a['tile']==b['tile']:return False
    x,y=a['box'],b['box'];over=intersection(x,y)
    # High spatial agreement including partial lines; keep close adjacent lines separate.
    return iou(x,y)>=.55 or (over/min(area(x),area(y))>=.85 and min(area(x),area(y))/max(area(x),area(y))>=.45)

def clusters(obs):
    groups=[]
    for o in sorted(obs,key=lambda v:(-v['confidence'],-area(v['box']),v['id'])):
        options=[(min(iou(o['box'],r['box']) for r in g),i) for i,g in enumerate(groups) if all(compatible(o,r) for r in g)]
        if options:groups[max(options,key=lambda p:(p[0],-p[1]))[1]].append(o)
        else:groups.append([o])
    return sorted(groups,key=lambda g:(g[0]['box'][1],g[0]['box'][0],g[0]['id']))

# V413: reuse catalogue matcher, preserve conflicting names, no auto-preference from correlated tile reads.
def proposals(index,obs):
    result=[]
    for i,g in enumerate(clusters(obs),1):
        hits={}
        for o in g:
            if o['confidence']<.5:continue
            for e,kind in index.match(o['text']):
                h=hits.setdefault(e['name'],dict(**e,evidence=[]));h['evidence'].append(dict(observation=o['id'],kind=kind,tile=o['tile']))
        for h in hits.values():
            h['exact_tiles']=sorted({e['tile'] for e in h['evidence'] if e['kind'] in ('literal','year_alias')})
            h['approx_tiles']=sorted({e['tile'] for e in h['evidence'] if e['kind'] not in ('literal','year_alias')})
        ranked=sorted(hits.values(),key=lambda h:(-len(h['exact_tiles']),-len(h['approx_tiles']),h['name']))
        result.append(dict(id=f'A{i:04d}',box=g[0]['box'],observations=g,candidates=ranked,catalog_supported=bool(ranked),preferred_review_name=None,confirmed=False))
    return result

def predict(root,p,expected,folder,m,mh,raw):
    obs,excluded=import_batch(root,p,expected,folder,m,mh,raw)
    rows=proposals(apple.Index(Catalog(Path(root)/panel.CAT)),obs)
    return dict(schema='jarvis-apple-auto-prediction-v414',protocol_sha256=expected,input_sha256=mh,raw_sha256=sha(raw),rows=rows,excluded_geometry=excluded,automatic_text_proposals=True,automatic_physical_detection=False,native_origin_attested=False,confirmed=False,**FLAGS)

# V414: deterministic maximum-cardinality spatial pairing; names never influence pairing.
def pair(rows,regions):
    edges={i:sorted(((iou(r['box'],s['box']),j) for j,s in enumerate(regions) if iou(r['box'],s['box'])>=.30),key=lambda p:(-p[0],p[1])) for i,r in enumerate(rows)}
    assigned={}
    def visit(i,seen):
        for score,j in edges[i]:
            if j in seen:continue
            seen.add(j)
            if j not in assigned or visit(assigned[j],seen):assigned[j]=i;return True
        return False
    for i in sorted(edges,key=lambda i:(len(edges[i]),i)):visit(i,set())
    return sorted((i,j,iou(rows[i]['box'],regions[j]['box'])) for j,i in assigned.items())

def evaluate(root,p,expected,folder,m,mh,raw,pred,ph,photo,ref,reference_hash):
    if sha(pred)!=ph or predict(root,p,expected,folder,m,mh,raw)!=pred:raise ValueError('Prediction replay mismatch')
    if sha(ref)!=reference_hash:raise ValueError('Reference hash mismatch')
    receipt=panel.intake(root,p,expected,photo,ref)
    if receipt['receipt']['photo_sha256']!=m['source_sha256'] or [ref['width'],ref['height']]!=m['size']:raise ValueError('Wrong reference photo')
    # Verify actual image derivation, not merely self-consistent manifest hashes.
    blob=read_input(photo);im=photo_image(blob,p)
    if digest(blob)!=m['source_sha256']:raise ValueError('Photo changed')
    for r in m['reads']:
        buf=io.BytesIO();old.profile_image(im,r['box'],'tile').save(buf,'PNG')
        if digest(buf.getvalue())!=r['image_sha256']:raise ValueError('Image derivation mismatch')
    regions=checked(ref['regions']);rows=[r for r in pred['rows'] if r['catalog_supported']]
    matches=pair(rows,regions);details=[]
    for i,j,overlap in matches:
        r,s=rows[i],regions[j];label=s['expected'];names=[h['name'] for h in r['candidates']]
        details.append(dict(proposal=r['id'],reference=s['id'],iou=overlap,expected=label,candidate_found=any(old.equal_name(n,label) for n in names) if label else None,top3_found=any(old.equal_name(n,label) for n in names[:3]) if label else None))
    known=sum(s['expected'] is not None for s in regions);found=sum(d['candidate_found'] is True for d in details);n=len(matches)
    return dict(schema='jarvis-apple-auto-evaluation-v414',receipt=receipt,prediction_sha256=ph,reference_sha256=reference_hash,metrics=dict(reference_labels=len(regions),known_labels=known,proposals=len(rows),spatial_matches=n,false_positive_proposals=len(rows)-n,missed_labels=len(regions)-n,spatial_precision=n/len(rows) if rows else None,spatial_recall=n/len(regions) if regions else None,candidate_found=found,end_to_end_candidate_recall=found/known if known else None,top3_found=sum(d['top3_found'] is True for d in details)),details=details,unmatched_reference=[s['id'] for j,s in enumerate(regions) if j not in {j for i,j,v in matches}],unmatched_proposals=[r['id'] for i,r in enumerate(rows) if i not in {i for i,j,v in matches}],iou_threshold=.30,independence_verified=False,native_origin_attested=False,physical_detection_measured=False,**FLAGS)

def main(argv=None):
    q=argparse.ArgumentParser(description=__doc__);sub=q.add_subparsers(dest='cmd',required=True)
    for cmd in ('freeze','prepare','native','predict','evaluate'):
        a=sub.add_parser(cmd);a.add_argument('root')
        if cmd!='freeze':a.add_argument('protocol');a.add_argument('expected')
        if cmd in ('prepare','evaluate'):a.add_argument('photo')
        if cmd in ('native','predict','evaluate'):a.add_argument('folder');a.add_argument('manifest_hash')
        if cmd in ('predict','evaluate'):a.add_argument('raw')
        if cmd=='evaluate':
            for k in ('prediction','prediction_hash','reference','reference_hash'):a.add_argument(k)
        a.add_argument('--out',required=True)
    a=q.parse_args(argv);private_dir(Path(a.out).parent)
    if Path(a.out).exists():raise FileExistsError(a.out)
    if a.cmd=='freeze':r=freeze(a.root)
    else:
        args=(a.root,load(a.protocol),a.expected)
        if a.cmd=='prepare':r=prepare(*args,a.photo,a.out);print(sha(r));return
        args+=(a.folder,load(Path(a.folder)/'input.json'),a.manifest_hash)
        if a.cmd=='native':r=native_read(*args)
        elif a.cmd=='predict':r=predict(*args,load(a.raw))
        else:r=evaluate(*args,load(a.raw),load(a.prediction),a.prediction_hash,a.photo,load(a.reference),a.reference_hash)
    write_new(a.out,r);print(sha(r))
if __name__=='__main__':main()
