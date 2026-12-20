"""Experimental, offline comparison of already cropped car images. Never confirms identity."""
from dataclasses import dataclass
from math import isfinite
import numpy as np
from PIL import Image, ImageOps

SIZE = (96, 48)
MEDIA = {"body", "package"}

@dataclass(frozen=True)
class View:
    variant: str
    view_id: str
    media: str
    image: Image.Image

def prepare(image):
    if not isinstance(image, Image.Image) or min(image.size) < 32 or image.width*image.height > 24_000_000:
        raise ValueError("Invalid image dimensions")
    im = ImageOps.exif_transpose(image).convert("RGB")
    a = np.asarray(im.resize(SIZE, Image.Resampling.BILINEAR), dtype=np.float32)/255
    return a, im.width/im.height

def useful(a):
    return float(np.mean(np.abs(np.diff(a, axis=1))) + np.mean(np.abs(np.diff(a, axis=0)))) > .012

def transform(a, dx, dy, scale, angle):
    """Inverse coordinate mapping for bounded 2D registration; outside pixels excluded."""
    h, w = a.shape[:2]
    y, x = np.indices((h,w), dtype=np.float32)
    x = x - (w-1)/2 - dx
    y = y - (h-1)/2 - dy
    t = np.deg2rad(angle)
    sx = (np.cos(t)*x + np.sin(t)*y)/scale + (w-1)/2
    sy = (-np.sin(t)*x + np.cos(t)*y)/scale + (h-1)/2
    valid = (sx >= 0) & (sx < w-1) & (sy >= 0) & (sy < h-1)
    ix = np.clip(np.floor(sx).astype(int),0,w-2)
    iy = np.clip(np.floor(sy).astype(int),0,h-2)
    fx = np.clip(sx-ix,0,1)[...,None]
    fy = np.clip(sy-iy,0,1)[...,None]
    b = (a[iy,ix]*(1-fx)+a[iy,ix+1]*fx)*(1-fy)+(a[iy+1,ix]*(1-fx)+a[iy+1,ix+1]*fx)*fy
    return b, valid

def compare_pixels(q, r, valid):
    """Bounded exposure correction and a capped glare exclusion, with coverage penalty."""
    coverage = float(valid.mean())
    if coverage < .75:
        return None
    ql, rl = q.mean(axis=2), r.mean(axis=2)
    # Estimate exposure only where both images contain usable, non-clipped values.
    fit = valid & (ql>.08) & (rl>.08) & (ql<.90) & (rl<.90)
    gain = float(np.clip(np.median(ql[fit]/rl[fit]),.7,1.4)) if fit.sum() > 100 else 1.
    corrected = np.clip(r*gain,0,1)
    glare = valid & (q.min(axis=2)>.93) & (q.max(axis=2)-q.min(axis=2)<.06) & (corrected.mean(axis=2)<.78)
    glare_fraction = float(glare.sum()/valid.sum())
    if glare_fraction > .12:
        return None
    keep = valid & ~glare
    # Compare local color and local contrast; no semantic decal/logo claim.
    color = float(np.abs(q-corrected)[keep].mean())
    edges = []
    for axis in (0,1):
        m = (keep[1:,:]&keep[:-1,:]) if axis==0 else (keep[:,1:]&keep[:,:-1])
        a = np.diff(q,axis=axis)
        b = np.diff(corrected,axis=axis)
        if m.any():
            edges.append(float(np.abs(a-b)[m].mean()))
    edge = min(1.,sum(edges)/max(1,len(edges))*3)
    score = float(np.clip(1-.7*color-.3*edge-.08*(1-coverage)-.5*glare_fraction,0,1))
    return dict(score=score, coverage=coverage, glare_fraction=glare_fraction, exposure_gain=gain,
                color_error=color, edge_error=edge)

def compare(query, reference, *, geometry=True):
    """Stages 1-3: offset, scale, exposure/glare. Stage 4: small in-plane rotation."""
    q, qr = prepare(query)
    r, rr = prepare(reference)
    if not useful(q) or not useful(r):
        return None
    if max(qr/rr,rr/qr)>1.35:
        return None
    offsets = (-6,0,6) if geometry else (0,)
    scales = (.90,1.,1.10) if geometry else (1.,)
    angles = (-6,0,6) if geometry else (0,)
    best = None
    for dx in offsets:
        for dy in offsets:
            for scale in scales:
                for angle in angles:
                    if dx==dy==angle==0 and scale==1.:
                        warped, valid = r, np.ones(r.shape[:2],dtype=bool)
                    else:
                        warped, valid = transform(r,dx,dy,scale,angle)
                    result = compare_pixels(q,warped,valid)
                    if result is None:
                        continue
                    result["score"] = max(0., result["score"]-.004*(abs(dx)+abs(dy))/6-.004*abs(angle)/6-.004*abs(scale-1)/.1)
                    result.update(dx=dx,dy=dy,scale=scale,angle=angle)
                    if best is None or result["score"]>best["score"]:
                        best=result
    return best

def rank(query, media, views, *, min_score=.88, min_margin=.045):
    """Stages 4-5: compare actual same-medium views, group per variant, abstain on uncertainty.
    Thresholds are experimental, scores are not probabilities. Caller supplies curated views.
    """
    if media not in MEDIA or not (isfinite(min_score) and isfinite(min_margin) and 0<=min_score<=1 and 0<min_margin<=1):
        raise ValueError("Invalid media or thresholds")
    if len(views)>64:
        raise ValueError("Pilot limited to 64 views")
    best, seen = {}, set()
    for v in views:
        if not isinstance(v,View) or not v.variant or not v.view_id or v.media not in MEDIA or v.view_id in seen:
            raise ValueError("Invalid or duplicate view")
        seen.add(v.view_id)
        if v.media!=media:
            continue
        result = compare(query,v.image)
        if result is None:
            continue
        result.update(variant=v.variant,view_id=v.view_id)
        if v.variant not in best or result["score"]>best[v.variant]["score"]:
            best[v.variant]=result
    candidates=sorted(best.values(),key=lambda x:(-x["score"],x["variant"]))
    margin = candidates[0]["score"]-candidates[1]["score"] if len(candidates)>1 else None
    if not candidates: status="insufficient_evidence"
    elif candidates[0]["score"]<min_score: status="low_similarity"
    elif margin is None: status="insufficient_competition"
    elif margin<min_margin: status="ambiguous"
    else: status="review_candidate"
    return dict(status=status,candidates=candidates,margin=margin,identity_confirmed=False,
                field_accuracy_measured=False)
