"""Generate bounded, auditable re-OCR crops, without using reference labels."""
import argparse,io,json,math,tempfile,shutil
from pathlib import Path
from PIL import Image,ImageOps
from .evidence import FLAGS,validate_observations
from .workflow import digest,read_input,read_saved
from .transfer import encoded
from .label_groups import group
from .rank import key

def plan(scan):
    validate_observations(scan); groups,unassigned=group(scan);w,h=scan['width'],scan['height']; targets=[]
    for i,b,os in groups:targets.append((i,b,'grouped_label'))
    for o in unassigned:
        l,t,r,b=o['box']
        if len(key(o['text']))>=4 and (r-l)*w>=2*(b-t)*h and o['reason']=='low_confidence':targets.append((o['id'],o['box'],'low_confidence_horizontal'))
    rows=[]
    for id,b,reason in targets:
        l,t,r,d=b; ph=max(4,(d-t)*h);px=max(8,ph*2)
        rect=[max(0,math.floor(l*w-px)),max(0,math.floor(t*h-ph)),min(w,math.ceil(r*w+px)),min(h,math.ceil(d*h+ph))]
        if rect[2]-rect[0]<8 or rect[3]-rect[1]<4:continue
        if any(all(abs(a-z)<=3 for a,z in zip(rect,q['rect'])) for q in rows):continue
        if len(rows)>=80:break
        rows.append(dict(id=f'C{len(rows)+1:04d}',target=id,reason=reason,rect=rect))
    return dict(schema='jarvis-crop-plan-v49',source_sha256=scan['source_sha256'],scan_sha256=digest(encoded(scan)),width=w,height=h,targets=len(targets),regions=rows,**FLAGS)

def render(scan,blob,out,*,development_copy=False):
    if digest(blob)!=scan['source_sha256'] and not development_copy:raise ValueError('Photo hash mismatch')
    out=Path(out)
    if out.exists():raise FileExistsError(out)
    p=plan(scan)
    with Image.open(io.BytesIO(blob)) as src:
        if src.width*src.height>24_000_000 or getattr(src,'n_frames',1)!=1:raise ValueError('Invalid photo')
        im=ImageOps.exif_transpose(src).convert('RGB')
    if im.size!=(p['width'],p['height']):raise ValueError('Wrong size')
    out.parent.mkdir(parents=True,exist_ok=True);tmp=Path(tempfile.mkdtemp(prefix='.v49-',dir=out.parent));files=[]
    try:
        for r in p['regions']:
            crop=im.crop(r['rect']);factor=min(4,1600/max(crop.size));size=tuple(max(1,round(n*factor)) for n in crop.size);crop=crop.resize(size,Image.Resampling.LANCZOS)
            for variant,img in [('rgb',crop),('contrast',ImageOps.autocontrast(ImageOps.grayscale(crop)))]:
                name=r['id']+'_'+variant+'.png'; img.save(tmp/name);files.append(dict(file=name,region=r['id'],sha256=digest((tmp/name).read_bytes()),size=list(img.size),variant=variant))
        p.update(photo_sha256=digest(blob),photo_verified_locally=digest(blob)==scan['source_sha256'],files=files)
        (tmp/'plan.json').write_bytes(encoded(p)+b'\n')
        if out.exists():raise FileExistsError(out)
        tmp.rename(out)
    finally:
        if tmp.exists():shutil.rmtree(tmp)
    return p

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--saved-scan',required=True);p.add_argument('--out',required=True);a=p.parse_args();scan,blob,*_=read_saved(a.saved_scan);r=render(scan,blob,a.out);print(json.dumps({'crops':len(r['regions']),'files':len(r['files']),'folder':a.out}))
if __name__=='__main__':main()
