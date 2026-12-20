"""Experimental offline rotation/crop leakage audit; no production changes."""
from hashlib import sha256
from io import BytesIO
from PIL import Image, ImageOps
from .calibration_v600 import audit_splits, run_trial
from .calibration_v605 import uncertainty


def signatures(raw):
    if not isinstance(raw, bytes) or not raw or len(raw)>20_000_000:
        raise ValueError('invalid image bytes')
    with Image.open(BytesIO(raw)) as im:
        if im.width*im.height>16_000_000 or min(im.size)<9:
            raise ValueError('invalid image dimensions')
        gray=ImageOps.exif_transpose(im).convert('L')
        gray.thumbnail((256,256))
    result=[]
    for rotation in range(4):
        image=gray.rotate(90*rotation,expand=True)
        w,h=image.size
        for fraction in (1.0,.8,.6):
            cw,ch=max(1,round(w*fraction)),max(1,round(h*fraction))
            x,y=(w-cw)//2,(h-ch)//2
            crop=image.crop((x,y,x+cw,y+ch))
            p=list(crop.resize((9,8)).tobytes())
            bits=sum((p[y*9+x]>p[y*9+x+1])<<(y*8+x) for y in range(8) for x in range(8))
            result.append((rotation*90,fraction,bits))
    return sha256(raw).hexdigest(),result


def audit_transforms(calibration,holdout,images,*,distance=4,max_comparisons=1_000_000):
    if type(distance) is not int or not 0<=distance<=64 or type(max_comparisons) is not int or not 1<=max_comparisons<=1_000_000:
        raise ValueError('invalid audit limits')
    a,b=list(calibration),list(holdout)
    audit_splits(a,b)
    if len(a)+len(b)>2000 or len(a)*len(b)*144>max_comparisons:
        raise ValueError('audit size limit')
    def read(rows):
        out=[]
        for r in rows:
            digest,s=signatures(images[r['id']])
            if digest!=r['source_sha256']: raise ValueError('source hash mismatch')
            out.append((r['id'],s))
        return out
    left,right=read(a),read(b)
    matches=[]
    for i,x in left:
        for j,y in right:
            d,rx,fx,ry,fy=min(((u^v).bit_count(),ra,fa,rb,fb) for ra,fa,u in x for rb,fb,v in y)
            if d<=distance:
                matches.append(dict(calibration=i,holdout=j,distance=d,calibration_rotation=rx,holdout_rotation=ry,calibration_crop=fx,holdout_crop=fy))
    return dict(source_hashes_verified=True,near_matches=matches,review_required=bool(matches),independence_verified=False,comparisons=len(a)*len(b)*144,method='rotation and central crop dHash; heuristic')


def transformed_trial(calibration,holdout,images,thresholds,*,distance=4,max_comparisons=1_000_000,**policy):
    a,b=list(calibration),list(holdout)
    audit=audit_transforms(a,b,images,distance=distance,max_comparisons=max_comparisons)
    trial=None if audit['review_required'] else run_trial(a,b,thresholds,**policy)
    return dict(audit=audit,trial=trial,holdout_uncertainty=uncertainty(trial['holdout']) if trial and trial['holdout'] else None,calibrated=False,production_change=False)
