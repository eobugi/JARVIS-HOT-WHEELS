"""Experimental Premium package proposals. Calibration image is development only.
No physical count, identity, variant, price or field-accuracy confirmation.
"""
import argparse, base64, hashlib, html, io, json, math, sys, subprocess, types
from itertools import combinations
from pathlib import Path
import numpy as np
from scipy import ndimage as ndi, signal
from PIL import Image, ImageOps, ImageDraw

HEAD='92fb1acb5859b749b03f09d0ec267215d2b7d847'
PHOTO='0fdd6375903bd5858bdba900482d01021631d4c9b8cc7a136c884cda889846a9'
OCR='d6fb105b53feeba070817435a85d53a710065d9c59a13adcb4067865ee506bbc'
FIRST_SHA='d261726a1235bafbd73e95ef8dadcf3c721f21e1f86ab3b305da5ea5ecfedd23'
OLD_SCRATCH='PREFLIGHT_CZ10_54e4d55b49724edb811207be9763a5ff'
SWIFT='JARVIS_HOT_WHEELS_RESEARCH_V24_PREVIEW/preview_v16/vision_boxes.swift'
SHA_SWIFT='ccf587e16e64d5291c90f4fe5e67ef0e80dcd43f44b5e9ea0da59a85cd2ab8e9'
# Binary color mask, from a single logo in the user's diagnostic panel
# (not a catalogue reference and not an independent training/evaluation split).
TEMPLATE='AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAgAAAAAAAAAAA///AAAAAAAAAAf/+/wAAAAAAAACf///0AAAAAAAA/f//++AAAAAAAX+f////DAAAAAD/+P///6ABAAAC/h/P///5AAgTD/+8/////5ADYP///+/////xAD/8H////////xADnkH////////5ABwAD///f////9AA4AB//+f/////AAcA////f////+AAP/+////////uAA3/P//++////oAA//9////x///oAA/77//9/Bv//wAAcAD//z7gP//wAAPAH/8v4AAAAAAADwP/58AAAAAAAAD+f//AAAAAAAAAMg//+AAAAAAAAAAB//AAAAAAAAAAAAAAAAAAAAAAA'
def need(ok,msg):
    if not ok: raise ValueError(msg)
def sha(b):return hashlib.sha256(b).hexdigest()
def gold(im):
    r,g,b=np.asarray(im.convert('RGB'),dtype=np.float32).transpose(2,0,1)
    return ((r>90)&(g>65)&(r>g*1.01)&(g>b*1.4)&(r>b*1.6)&(g>r*.5)).astype(np.float32)
def logo_template():
    return np.unpackbits(np.frombuffer(base64.b64decode(TEMPLATE),dtype=np.uint8))[:28*84].reshape(28,84)
def anchors(im):
    w=942;h=round(im.height*w/im.width)
    need(100<=h<=1800,'Unsupported layout aspect ratio')
    m=gold(im.resize((w,h),Image.Resampling.BILINEAR))
    t=logo_template();best=np.zeros(m.shape);wh=np.zeros(m.shape+(2,),int)
    for width in range(32,101,5):
        for angle in (-9,0,9):
            p=Image.fromarray(np.uint8(t*255)).resize((width,round(width/3)),Image.Resampling.BILINEAR).rotate(angle,resample=Image.Resampling.BILINEAR,expand=True)
            a=np.asarray(p,dtype=np.float32)/255
            a-=a.mean();hh,ww=a.shape
            num=signal.fftconvolve(m,a[::-1,::-1],mode='same')
            count=signal.fftconvolve(m,np.ones(a.shape,dtype=np.float32),mode='same')
            den=np.sqrt(np.maximum(count-count**2/a.size,1e-5)*np.sum(a*a))
            score=np.clip(num/den,-1,1);score[count<.08*a.size]=0
            win=score>best;best[win]=score[win];wh[win]=[ww,hh]
    peaks=(best==ndi.maximum_filter(best,size=(19,26)))&(best>=.65)
    pts=sorted([(float(best[y,x]),int(x),int(y),int(wh[y,x,0]),int(wh[y,x,1])) for y,x in zip(*np.where(peaks))],reverse=True)[:100]
    return pts,(w,h)

def fit_rows(pts,W,H):
    pts=[p for p in pts if p[0]>=.65];results=[]
    while len(pts)>=3 and len(results)<15:
        best=None
        for a,b in combinations(pts,2):
            if a[1]>b[1]:a,b=b,a
            dx=b[1]-a[1]
            if dx<W*.06:continue
            slope=(b[2]-a[2])/dx
            if abs(slope)>.18:continue
            for distance in range(1,7):
                step=dx/distance
                if not W*.065<=step<=W*.27:continue
                slots={}
                for p in pts:
                    if not .20*step<=p[3]<=.68*step:continue
                    k=round((p[1]-a[1])/step)
                    ex=abs(p[1]-(a[1]+step*k))/step
                    ey=abs(p[2]-(a[2]+slope*(p[1]-a[1])))/step
                    if ex>.14 or ey>.24:continue
                    merit=p[0]-.6*ex-.6*ey
                    if k not in slots or merit>slots[k][0]:slots[k]=(merit,p)
                if len(slots)<3:continue
                lo,hi=min(slots),max(slots)
                gap=hi-lo+1-len(slots)
                if gap>1 or hi-lo>10:continue
                chosen=[slots[k][1] for k in sorted(slots)]
                if sum(p[0] for p in chosen)/len(chosen)<.72:continue
                score=sum(1+v[0] for v in slots.values())-.9*gap
                if best is None or score>best[0]:best=(score,step,slope,a,chosen,lo,hi,slots)
        if best is None:break
        _,step,slope,a,chosen,lo,hi,slots=best
        results.append(best)
        pts=[p for p in pts if abs(p[2]-(a[2]+slope*(p[1]-a[1])))>step*.24]
    return sorted(results,key=lambda r:sum(p[2] for p in r[4])/len(r[4]))

def propose(im):
    pts,(w,h)=anchors(im);rows=fit_rows(pts,w,h)
    # Reject isolated row model: this detector is for repeated packages.
    if len(rows)<2:return []
    out=[]
    for i,(_,step,slope,a,chosen,lo,hi,slots) in enumerate(rows):
        center=float(np.median([p[2] for p in chosen]))
        def top(row,j):
            _,st,sl,aa,_,l,_,ss=row
            k=l+j;x=aa[1]+st*k
            y=(ss[k][1][2] if k in ss else aa[2]+sl*(x-aa[1]))-.12*st
            return x,y,st
        if i+1<len(rows):
            nextrow=rows[i+1];nc=float(np.median([p[2] for p in nextrow[4]]))
            height=nc-center
        else:
            prev=rows[i-1];pc=float(np.median([p[2] for p in prev[4]]))
            height=(center-pc)*(step/prev[1])**1.3
        if not .48*step<=height<=1.9*step:continue
        for k in range(lo,hi+1):
            evidence=slots.get(k);j=k-lo
            x,y,st=top(rows[i],j)
            if i+1<len(rows) and rows[i+1][6]-rows[i+1][5]==hi-lo:
                # The next row provides a perspective-aware lower edge.
                bx,by,bs=top(rows[i+1],j)
            elif i==len(rows)-1 and rows[i-1][6]-rows[i-1][5]==hi-lo:
                px,py,ps=top(rows[i-1],j)
                bx=x+(x-px)*step/ps;by=y+height+.12*step;bs=step+(step-ps)*step/ps
            else:
                bx,by,bs=x,y+height,st
            if by-y<.43*step:continue
            q=[[(x-.30*st)/w,y/h],[(x+.70*st)/w,y/h],
               [(bx+.70*bs)/w,by/h],[(bx-.30*bs)/w,by/h]]
            clipped=any(not 0<=v<=1 for pt in q for v in pt)
            q=[[max(0.,min(1.,v)) for v in pt] for pt in q]
            box=[min(p[0] for p in q),min(p[1] for p in q),max(p[0] for p in q),max(p[1] for p in q)]
            if box[2]-box[0]<step*.55/w or box[3]-box[1]<height*.5/h:continue
            out.append(dict(id=f'R{i+1:02d}C{j+1:02d}',box=box,quad=q,
                anchor_supported=evidence is not None,score=round(evidence[1][0],4) if evidence else None,
                geometry_verified=False,clipped=clipped))
    return out

def pixel(box,im):
    w,h=im.size
    return (math.floor(box[0]*w),math.floor(box[1]*h),math.ceil(box[2]*w),math.ceil(box[3]*h))
def crops(im,regions,target):
    files={}
    for row in regions:
        if not row['anchor_supported']:continue
        q=[(x*im.width,y*im.height) for x,y in row['quad']]
        width=max(16,round((math.dist(q[0],q[1])+math.dist(q[2],q[3]))/2))
        height=max(16,round((math.dist(q[0],q[3])+math.dist(q[1],q[2]))/2))
        crop=im.transform((width,height),Image.Transform.QUAD,tuple(v for i in (0,3,2,1) for v in q[i]),resample=Image.Resampling.BICUBIC)
        # Two separate reads; label band is a hypothesis, never independent evidence.
        for mode,part in [('full',crop),('lower',crop.crop((0,int(crop.height*.57),crop.width,crop.height)))]:
            p=target/(row['id']+'_'+mode+'.png')
            part=ImageOps.expand(part.resize((part.width*2,part.height*2),Image.Resampling.LANCZOS),12,fill='white')
            with p.open('xb') as f:part.save(f,'PNG')
            files[p.name]=p
        # Coarse color description only, not a visual identity match.
        q=np.asarray(crop.resize((8,8)).convert('RGB')).astype(int)
        row['packaging_mean_rgb']=[int(v) for v in q.mean(axis=(0,1))]
    return files

def validate_ocr(raw,expected):
    need(isinstance(raw,list) and len(raw)==len(expected),'Incomplete crop OCR')
    by={}
    for item in raw:
        need(isinstance(item,dict) and set(item)=={'file','lines'} and item['file'] in expected and item['file'] not in by,'Unexpected crop OCR file')
        lines=item['lines'];need(isinstance(lines,list) and len(lines)<=1000,'OCR line limit')
        for line in lines:
            need(isinstance(line,dict) and set(line)=={'text','confidence','box'},'OCR schema')
            b=line['box'];c=line['confidence']
            need(isinstance(line['text'],str) and 0<len(line['text'])<=1000 and type(c) in (float,int) and math.isfinite(c) and 0<=c<=1,'OCR confidence/text')
            need(isinstance(b,list) and len(b)==4 and all(type(v) in (float,int) and math.isfinite(v) and -1e-6<=v<=1+1e-6 for v in b) and b[0]<b[2] and b[1]<b[3],'OCR box')
        by[item['file']]=lines
    return by

def native(files,pilot,target):
    cache=target/'swift_cache';cache.mkdir()
    raw=[];paths=list(files.values())
    for i in range(0,len(paths),20):
        batch=paths[i:i+20]
        r=subprocess.run(['/usr/bin/swift','-module-cache-path',str(cache),str(pilot/SWIFT),*map(str,batch)],capture_output=True,timeout=300)
        (target/f'ocr_{i:03d}.stderr').write_bytes(r.stderr)
        need(r.returncode==0 and len(r.stdout)<=20_000_000,'Native crop OCR failed')
        (target/f'ocr_{i:03d}.json').write_bytes(r.stdout)
        data=json.loads(r.stdout);validate_ocr(data,{p.name for p in batch});raw.extend(data)
    return validate_ocr(raw,set(files))

def candidates(lines,index):
    hits={}
    for mode,read in lines.items():
        for l in read:
            if l['confidence']<.5:continue
            for e,kind in index.match(l['text']):
                rec=hits.setdefault(e['name'],dict(**e,evidence=[]))
                rec['evidence'].append(dict(mode=mode,kind=kind,text=l['text'],confidence=l['confidence']))
    preferred=[r for r in hits.values() if r['eligible'] and not r['excluded'] and any(e['kind']=='literal' for e in r['evidence'])]
    return dict(candidates=sorted(hits.values(),key=lambda x:x['name']),review_hint=preferred[0]['name'] if len(preferred)==len(hits)==1 else None)

def panel(im,regions,target):
    copy=im.copy();draw=ImageDraw.Draw(copy)
    for r in regions:
        box=pixel(r['box'],im);color='#00ff91' if r['anchor_supported'] else '#ffbf00'
        pts=[(round(x*im.width),round(y*im.height)) for x,y in r['quad']];draw.line(pts+[pts[0]],fill=color,width=max(2,im.width//450));draw.text((box[0]+2,box[1]+2),r['id'],fill=color)
    with (target/'geometry.png').open('xb') as f:copy.save(f,'PNG')
    rows=[]
    for r in regions:
        hints=r.get('review',{}); names=', '.join(x['name'] for x in hints.get('candidates',[]))
        texts=' | '.join(l['text'] for lines in r.get('ocr',{}).values() for l in lines)
        image=f'<img width="220" src="{r["id"]}_full.png">' if r['anchor_supported'] else 'Brak kotwicy, pole niepotwierdzone'
        rows.append(f'<section><h2>{r["id"]}</h2>{image}<p>{html.escape(names)}</p><p>{html.escape(texts)}</p></section>')
    page='<!doctype html><meta charset="utf-8"><title>Premium diagnostyka</title><style>body{font:16px system-ui;background:#17202a;color:white;margin:20px}main{display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:16px}section{background:#263443;padding:12px;overflow-wrap:anywhere}img{max-width:100%}</style><h1>Premium: propozycje, nie potwierdzone modele</h1><p>Zielony: logo i geometria rzędu. Żółty: brak logo. Wszystkie ramki wymagają kontroli.</p><img src="geometry.png"><main>'+''.join(rows)+'</main>'
    with (target/'review.html').open('x') as f:f.write(page)

def child(pilot,source,target,expected):
    raw=source.read_bytes();need(len(raw)<=30_000_000 and sha(raw)==expected,'Source SHA mismatch')
    with Image.open(io.BytesIO(raw)) as src:
        need(src.width*src.height<=24_000_000 and getattr(src,'n_frames',1)==1,'Image limit')
        im=ImageOps.exif_transpose(src).convert('RGB')
    regions=propose(im);files=crops(im,regions,target)
    by=native(files,pilot,target) if files else {}
    sys.path.insert(0,str(pilot/'HOT_WHEELS_V104_PREVIEW'))
    from jarvis_hw import apple_review_v399 as apple
    from jarvis_hw.rank import Catalog
    from jarvis_hw import photo_retry_v709 as retry
    index=apple.Index(Catalog(pilot/retry.CAT))
    for row in regions:
        if row['anchor_supported']:
            row['ocr']={m:by[row['id']+'_'+m+'.png'] for m in ('full','lower')}
            row['review']=candidates(row['ocr'],index)
    panel(im,regions,target)
    report=dict(status='premium_diagnostic_completed',source_sha256=expected,anchor_proposals=sum(r['anchor_supported'] for r in regions),
        missing_anchor_proposals=sum(not r['anchor_supported'] for r in regions),ocr_crops=len(files),
        unique_review_hints=sum(bool(r.get('review',{}).get('review_hint')) for r in regions),
        physical_count_confirmed=False,variant_confirmed=False,field_accuracy_measured=False,visual_reference_ranking=False,
        development_image=True,regions=regions)
    with (target/'premium_report.json').open('x') as f:json.dump(report,f,ensure_ascii=False,indent=2)
    print(json.dumps({k:v for k,v in report.items() if k!='regions'},indent=2),flush=True)

def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--expected-head',required=True)
    a=parser.parse_args()
    need(sys.flags.isolated and sys.dont_write_bytecode,'Use -I -B')
    patches=Path.home()/'Downloads/JARVIS HOT WHEELS/REPO_HOT_WHEELS_PARTIAL/CZ9_PATCHES'
    first=patches/'HW_V709_CZ10_GUARDED_FIRST_SCAN.py';raw=first.read_bytes()
    need(sha(raw)==FIRST_SHA,'FIRST_SCAN adapter SHA mismatch')
    f=types.ModuleType('_guarded_scan');f.__file__=str(first);exec(compile(raw,str(first),'exec'),f.__dict__)
    g=f.load(Path('/Volumes/Extreme SSD/JOANNA/ARCHIWA WSPÓLNE/NARZEDZIA/JOANNA_GUARD.py'),f.GUARD_SHA).Guard()
    g.physical();need(g.device=='M4','M4 only');g.require_ssd()
    b=f.load(patches/'HW_V709_CZ10_GUARDED_PREFLIGHT.py',f.BASE_SHA)
    o=f.load(patches/'HW_V709_CZ10_OCR_PREFLIGHT.py',f.OCR_SHA)
    head=a.expected_head;g.code_path(Path(__file__),'hot-wheels',head)
    need(Path(__file__)==patches/Path(__file__).name,'Run committed module from repo')
    before,_=b.inspect(g,head,anchor=HEAD);ocr=o.validate_ocr(g,OCR);b.require_venv(g)
    _,root,pilot,_=b.gates(g,head,anchor=HEAD)
    need(Path(sys.prefix)==root/'DEPENDENCIES_CZ10_V709/venv','Accepted SSD venv required')
    source=g.source(root/OLD_SCRATCH/'input.png','hot-wheels')
    old=g.source(root/OLD_SCRATCH/'GUARDED_FIRST_SCAN_RECEIPT.json','hot-wheels')
    receipt_raw=f.read_regular(old,1_000_000);receipt=json.loads(receipt_raw)
    need(receipt.get('head')==HEAD and receipt.get('photo_sha256')==PHOTO and receipt.get('status')=='guarded_first_scan_completed' and receipt.get('pilot_unchanged') is True,'Previous receipt mismatch')
    need(sha(f.read_regular(source,30_000_000))==PHOTO,'Old frozen image mismatch')
    b.pinned(g.source(pilot/SWIFT,'hot-wheels'),SHA_SWIFT)
    target,identity=b.make_scratch(g,head,anchor=HEAD);print('SSD scratch:',target,flush=True)
    code=f.read_regular(Path(__file__),1_000_000)
    invoke="import sys,base64,hashlib;from pathlib import Path;r=base64.b64decode(sys.argv[1]);assert hashlib.sha256(r).hexdigest()==sys.argv[2];d={'__name__':'_premium_child'};exec(compile(r,'premium_child','exec'),d);d['child'](*map(Path,sys.argv[3:6]),sys.argv[6])"
    try:
        need(b.sandbox_run(g,target,identity,['-c',b.SMOKE,str(target),str(pilot/'ASSEMBLY_PASS.txt')],30)==0,'Sandbox failed')
        rc=b.sandbox_run(g,target,identity,['-c',invoke,base64.b64encode(code).decode(),sha(code),str(pilot),str(source),str(target),PHOTO],2000)
    finally:
        after,_=b.inspect(g,head,anchor=HEAD);need(before==after,'Pilot/Git changed')
        need(o.validate_ocr(g,OCR)==ocr,'OCR changed')
        need(sha(f.read_regular(source,30_000_000))==PHOTO and f.read_regular(old,1_000_000)==receipt_raw,'Old session changed')
    need(rc==0,'Premium diagnostic failed; scratch preserved')
    report=json.loads(f.read_regular(target/'premium_report.json',20_000_000))
    need(report['source_sha256']==PHOTO and report['status']=='premium_diagnostic_completed','Report mismatch')
    need(all(report[k] is False for k in ('physical_count_confirmed','field_accuracy_measured','variant_confirmed','visual_reference_ranking')),'Unsafe report flags')
    result=dict(status='guarded_premium_diagnostic_completed',head=head,pilot_unchanged=True,production_modified=False,previous_session_unchanged=True,
        panel=str(target/'review.html'),panel_sha256=sha(f.read_regular(target/'review.html',20_000_000)),report_sha256=sha(f.read_regular(target/'premium_report.json',20_000_000)),
        counts={k:v for k,v in report.items() if k in ('anchor_proposals','missing_anchor_proposals','ocr_crops','unique_review_hints')},field_accuracy_measured=False)
    data=json.dumps(result,indent=2).encode();b.live(g,target,identity);g.write(g.destination(target/'PREMIUM_RECEIPT.json','hot-wheels','data',head),[data],sha(data))
    print(data.decode(),flush=True)
if __name__=='__main__':main()
