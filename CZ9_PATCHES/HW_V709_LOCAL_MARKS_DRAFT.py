"""Experimental local evidence for already-cropped cars, using part 4 registration.
Regions are operator supplied in query coordinates, not detected logos.
No automatic identity confirmation; scores are uncalibrated.
"""
from dataclasses import dataclass
from math import isfinite
import numpy as np
from PIL import Image, ImageOps
import HW_V709_ROBUST_VIEW_DRAFT as base

SIZE = (192,96)
ROLES = {"paint", "mark", "shape"}
@dataclass(frozen=True)
class Region:
    name: str
    role: str
    box: tuple  # normalized x0,y0,x1,y1 in oriented query crop

def region_bounds(regions):
    if not 1 <= len(regions) <= 8:
        raise ValueError("Require one to eight regions")
    result, names = [], set()
    for r in regions:
        if not isinstance(r,Region) or not r.name or r.name in names or r.role not in ROLES or len(r.box)!=4:
            raise ValueError("Invalid region")
        a,b,c,d=r.box
        if not all(isfinite(x) for x in r.box) or not (0<=a<c<=1 and 0<=b<d<=1):
            raise ValueError("Invalid normalized bounds")
        x,y,X,Y=round(a*SIZE[0]),round(b*SIZE[1]),round(c*SIZE[0]),round(d*SIZE[1])
        if min(X-x,Y-y)<8:
            raise ValueError("Region too small")
        if any(max(x,u)<min(X,U) and max(y,v)<min(Y,V) for _,(u,v,U,V) in result):
            raise ValueError("Overlapping evidence regions")
        result.append((r,(x,y,X,Y))); names.add(r.name)
    return result

def highres(im):
    if not isinstance(im,Image.Image) or min(im.size)<32 or im.width*im.height>24_000_000:
        raise ValueError("Invalid image")
    im=ImageOps.exif_transpose(im).convert("RGB")
    return np.asarray(im.resize(SIZE,Image.Resampling.BILINEAR),dtype=np.float32)/255, im.size

def details(q,r,mask,role):
    """Compare local color plus signed gradients; flat paint is allowed."""
    coverage=float(mask.mean())
    if coverage<.80:
        return None
    if role!="paint":
        # A featureless query cannot establish an absent marking.
        contrast=float(np.std(q[mask],axis=0).mean())
        if contrast<.035:
            return None
        # White saturation may be a real marking or glare. Do not mask it as if known.
        if float((q[mask].min(axis=1)>.96).mean())>.40:
            return None
    color=float(np.abs(q-r)[mask].mean())
    edges=[]
    for axis in (0,1):
        m=mask[1:]&mask[:-1] if axis==0 else mask[:,1:]&mask[:,:-1]
        if m.any():
            edges.append(float(np.abs(np.diff(q,axis=axis)-np.diff(r,axis=axis))[m].mean()))
    gradient=min(1.,4*sum(edges)/max(1,len(edges)))
    # Chromatic differences and local placement remain visible; no absolute logo labels.
    weights={"paint":(.9,.1),"mark":(.65,.35),"shape":(.35,.65)}
    wc,wg=weights[role]
    score=max(0.,1-wc*color-wg*gradient-.15*(1-coverage))
    return dict(score=score,color_error=color,gradient_error=gradient,coverage=coverage)

def evaluate(query,view,regions,occlusion=None):
    """Reuse part 4 pose/gain, then compare higher-resolution local evidence."""
    bounds=region_bounds(regions)
    q,qs=highres(query); r,rs=highres(view.image)
    if occlusion is None:
        occlusion=np.zeros(q.shape[:2],dtype=bool)
    if not isinstance(occlusion,np.ndarray) or occlusion.shape!=q.shape[:2] or occlusion.dtype!=bool:
        raise ValueError("Occlusion must be explicit normalized boolean mask")
    fit=base.compare(query,view.image)
    if fit is None:
        return None
    if fit["dx"]==fit["dy"]==fit["angle"]==0 and fit["scale"]==1:
        warped,valid=r,np.ones(r.shape[:2],dtype=bool)
    else:
        warped,valid=base.transform(r,2*fit["dx"],2*fit["dy"],fit["scale"],fit["angle"])
    warped=np.clip(warped*fit["exposure_gain"],0,1)
    local={}
    for reg,(x,y,X,Y) in bounds:
        # Never treat the interpolated resolution as genuine image detail.
        native=min((X-x)*min(qs[0],rs[0])/SIZE[0],(Y-y)*min(qs[1],rs[1])/SIZE[1])*min(1.,1/fit["scale"])
        if native<8:
            local[reg.name]=None
        else:
            local[reg.name]=details(q[y:Y,x:X],warped[y:Y,x:X],(valid&~occlusion)[y:Y,x:X],reg.role)
    usable=all(v is not None for v in local.values())
    local_score=float(np.mean([v["score"] for v in local.values()])) if usable else None
    fused=.35*fit["score"]+.65*local_score if usable else None
    return dict(variant=view.variant,view_id=view.view_id,global_score=fit["score"],local=local,
                local_score=local_score,score=fused)

def rank(query,media,views,regions,*,occlusion=None):
    """Rank annotated details; abstain for missing rival evidence and conflicting marks."""
    region_bounds(regions)
    if media not in base.MEDIA or not 1<=len(views)<=64:
        raise ValueError("Invalid media or view count")
    ids=set(); eligible=set(); best={}; unseen=set()
    for v in views:
        if not isinstance(v,base.View) or not v.variant or not v.view_id or v.view_id in ids or v.media not in base.MEDIA:
            raise ValueError("Invalid or duplicate view")
        ids.add(v.view_id)
        if v.media!=media: continue
        eligible.add(v.variant)
        p=evaluate(query,v,regions,occlusion)
        if p is None or p["score"] is None:
            unseen.add(v.variant); continue
        if v.variant not in best or p["score"]>best[v.variant]["score"]:
            best[v.variant]=p
    candidates=sorted(best.values(),key=lambda x:(-x["score"],x["variant"]))
    margin=None; conflicts=[]
    if not candidates or eligible-set(best):
        status="insufficient_evidence"
    elif len(candidates)<2:
        status="insufficient_competition"
    else:
        a,b=candidates[:2]; margin=a["score"]-b["score"]
        for reg in regions:
            rival=max(c["local"][reg.name]["score"] for c in candidates[1:])
            if rival-a["local"][reg.name]["score"]>.04:
                conflicts.append(reg.name)
        if a["global_score"]<.85 or a["score"]<.85:
            status="low_similarity"
        elif conflicts:
            status="conflicting_details"
        elif margin<.035:
            status="ambiguous"
        else:
            status="review_candidate"
    return dict(status=status,candidates=candidates,margin=margin,conflicts=conflicts,
                incomplete_variants=sorted(eligible-set(best)),incomplete_view_variants=sorted(unseen),
                identity_confirmed=False,field_accuracy_measured=False)
