"""Offline image provenance and uncertainty audit; no production changes."""
from hashlib import sha256
from io import BytesIO
from math import sqrt
from PIL import Image, ImageOps
from .calibration_v600 import audit_splits, run_trial


def fingerprint(raw):
    if not isinstance(raw, bytes) or not raw or len(raw)>20_000_000:
        raise ValueError('invalid image bytes')
    with Image.open(BytesIO(raw)) as im:
        if im.width*im.height>16_000_000:
            raise ValueError('image pixel limit')
        gray=ImageOps.exif_transpose(im).convert('L').resize((9,8))
        p=gray.tobytes()  # L mode: one unsigned byte per pixel, in row order.
    bits=sum((p[y*9+x]>p[y*9+x+1])<< (y*8+x) for y in range(8) for x in range(8))
    return sha256(raw).hexdigest(),bits


def audit_images(calibration,holdout,images,*,distance=4):
    if type(distance) is not int or not 0<=distance<=64:
        raise ValueError('invalid distance')
    a,b=list(calibration),list(holdout)
    audit_splits(a,b)
    if len(a)*len(b)>1_000_000 or len(a)+len(b)>2000:
        raise ValueError('audit size limit')
    def fingerprints(rows):
        out=[]
        for r in rows:
            digest,bits=fingerprint(images[r['id']])
            if digest!=r['source_sha256']:
                raise ValueError('source hash mismatch')
            out.append((r['id'],bits))
        return out
    left,right=fingerprints(a),fingerprints(b)
    matches=[]
    for i,x in left:
        for j,y in right:
            d=(x^y).bit_count()
            if d<=distance: matches.append(dict(calibration=i,holdout=j,distance=d))
    return dict(source_hashes_verified=True,near_matches=matches,review_required=bool(matches),independence_verified=False)


def wilson(success,total):
    if type(success) is not int or type(total) is not int or not 0<=success<=total:
        raise ValueError('invalid counts')
    if not total: return None
    z=1.959963984540054; p=success/total; d=1+z*z/total
    m=(p+z*z/(2*total))/d; h=z*sqrt(p*(1-p)/total+z*z/(4*total*total))/d
    return [max(0,m-h),min(1,m+h)]


def uncertainty(report):
    return dict(precision_ci=wilson(report['accepted_correct'],report['accepted']),unknown_false_accept_ci=wilson(report['wrong_unknown'],report['unknown']),known_recall_ci=wilson(report['accepted_correct'],report['known']),assumption='independent Bernoulli cases; clustering may invalidate intervals')


def audited_trial(calibration,holdout,images,thresholds,**policy):
    a,b=list(calibration),list(holdout)
    audit=audit_images(a,b,images)
    if audit['review_required']:
        return dict(audit=audit,trial=None,calibrated=False,production_change=False)
    trial=run_trial(a,b,thresholds,**policy)
    return dict(audit=audit,trial=trial,holdout_uncertainty=uncertainty(trial['holdout']) if trial['holdout'] else None,calibrated=False,production_change=False)
