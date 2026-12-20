"""Bounded capture plan from failed OCR, preserving geometry and rotation metadata."""
import io,tempfile,shutil
from pathlib import Path
from PIL import Image,ImageOps
from .ocr_diagnostics_v111 import audit
from .workflow import digest
from .transfer import encoded
from .geometry import iou
from .rank import tokens,GENERIC


def plan(scan,report,limit=24):
    if type(limit) is not int or not 1<=limit<=48:raise ValueError('Invalid crop limit')
    d=audit(scan,report);w,h=scan['width'],scan['height']; anchors=[]
    if w*h>24_000_000:raise ValueError('Image limit')
    for r in d['regions']:
        if not r['has_candidate']:anchors.append((0,r['id'],r['box']))
    for o in d['orphans']:
        t=tokens(o['text']);b=o['box']; ratio=(b[2]-b[0])*w/((b[3]-b[1])*h)
        if len(''.join(t))>=8 and len(t)>=2 and ' '.join(t) not in GENERIC and (ratio>=2 or ratio<=.5):anchors.append((1,o['id'],b))
    chosen=[]
    # Reserve one quarter of the budget for orphan observations when available.
    # Interleave rather than starving them on difficult scenes with many empty regions.
    groups={i:sorted(a for a in anchors if a[0]==i) for i in (0,1)}
    order=[]
    while groups[0] or groups[1]:
        for i in (0,0,0,1):
            if groups[i]:order.append(groups[i].pop(0))
    for priority,k,b in order:
        l,t,r,u=b; px=(r-l)*w;py=(u-t)*h; mx=max(12,px*.3);my=max(12,py*.8)
        rect=[max(0,int(l*w-mx)),max(0,int(t*h-my)),min(w,int(r*w+mx+1)),min(h,int(u*h+my+1))]
        if rect[2]-rect[0]<8 or rect[3]-rect[1]<8:continue
        box=[v/s for v,s in zip(rect,(w,h,w,h))]
        if any(iou(box,c['box'])>.55 for c in chosen):continue
        rotation=90 if py>2*px else 0
        chosen.append(dict(id=f'Q{len(chosen)+1:03d}',anchor=k,rect=rect,box=box,rotations=[0,90,270] if rotation else [0]))
        if len(chosen)==limit:break
    return dict(schema='jarvis-targeted-capture-v113',source_sha256=scan['source_sha256'],report_sha256=d['report_sha256'],width=w,height=h,regions=chosen,anchor_pool=len(anchors),limit=limit,native_ocr_executed=False)


def render(scan,report,blob,out,limit=24):
    p=plan(scan,report,limit);out=Path(out)
    if digest(blob)!=p['source_sha256'] or out.exists():raise ValueError('Wrong source or existing output')
    with Image.open(io.BytesIO(blob)) as src:
        if getattr(src,'n_frames',1)!=1 or src.width*src.height>24_000_000:raise ValueError('Unsupported image')
        im=ImageOps.exif_transpose(src).convert('RGB')
    if im.size!=(p['width'],p['height']):raise ValueError('Wrong dimensions')
    out.parent.mkdir(parents=True,exist_ok=True);tmp=Path(tempfile.mkdtemp(dir=out.parent));files=[]
    try:
        for r in p['regions']:
            crop=im.crop(r['rect']);scale=min(4,1200/max(crop.size));crop=crop.resize(tuple(max(1,round(n*scale)) for n in crop.size),Image.Resampling.LANCZOS)
            for rot in r['rotations']:
                c=crop.rotate(rot,expand=True);name=f"{r['id']}_{rot}.png";c.save(tmp/name);files.append(dict(file=name,region=r['id'],rotation_ccw=rot,size=list(c.size),sha256=digest((tmp/name).read_bytes())))
        p['files']=files;(tmp/'plan.json').write_bytes(encoded(p));(tmp/'MANIFEST.sha256').write_text(''.join(f'{digest(f.read_bytes())}  {f.name}\n' for f in sorted(tmp.iterdir())))
        if out.exists():raise FileExistsError(out)
        tmp.rename(out)
    finally:
        if tmp.exists():shutil.rmtree(tmp)
    return p


def source_box(rect,rotation,box,width,height):
    from .evidence import box_valid
    if not box_valid(box) or rotation not in (0,90,270) or not (0<=rect[0]<rect[2]<=width and 0<=rect[1]<rect[3]<=height):raise ValueError('Bad geometry')
    l,t,r,b=box
    if rotation==90:l,t,r,b=1-b,l,1-t,r
    elif rotation==270:l,t,r,b=t,1-r,b,1-l
    x,y,X,Y=rect;return [(x+l*(X-x))/width,(y+t*(Y-y))/height,(x+r*(X-x))/width,(y+b*(Y-y))/height]
