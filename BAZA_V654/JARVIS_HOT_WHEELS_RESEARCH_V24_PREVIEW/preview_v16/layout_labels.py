"""Automatic OCR label proposals, not automatic physical card counts.
All coordinates normalized to 0..1, no reference boxes during inference.
"""
from math import isfinite
from PIL import Image, ImageOps
from preview_v15.name_match import suggest, compact

def tiles(image):
    w,h=image.size
    if not (64<=w<=12000 and 64<=h<=12000 and w*h<=40000000):
        raise ValueError("Unsupported image dimensions")
    # Full view plus 4 overlapping tiles; each is processed without reference layout.
    plans=[(0,0,w,h)]
    for y0,y1 in [(0,.60),(.40,1)]:
        for x0,x1 in [(0,.60),(.40,1)]:
            plans.append((int(x0*w),int(y0*h),int(x1*w),int(y1*h)))
    for i,(l,t,r,b) in enumerate(plans):
        im=image.crop((l,t,r,b))
        # Cap long edge; upscale small text, preserve color on the full frame.
        if i: im=ImageOps.autocontrast(im.convert("L"))
        scale=min(2,2400/max(im.size))
        if abs(scale-1)>.001:
            im=im.resize(tuple(max(1,round(n*scale)) for n in im.size),Image.Resampling.LANCZOS)
        yield f"tile_{i}.png",(l/w,t/h,r/w,b/h),im

def box_valid(box):
    return len(box)==4 and all(isinstance(x,(int,float)) and isfinite(x) and 0<=x<=1 for x in box) and box[0]<box[2] and box[1]<box[3]

def translate(box,tile):
    if not box_valid(box) or not box_valid(tile):raise ValueError("Invalid box")
    l,t,r,b=tile
    return (l+box[0]*(r-l),t+box[1]*(b-t),l+box[2]*(r-l),t+box[3]*(b-t))

def overlap(a,b):
    # IoU or substantial overlap of smaller region, to merge repeat reads.
    area=lambda c:(c[2]-c[0])*(c[3]-c[1])
    ix=max(0,min(a[2],b[2])-max(a[0],b[0]))
    iy=max(0,min(a[3],b[3])-max(a[1],b[1]))
    intersection=ix*iy
    return intersection/min(area(a),area(b))

def proposals(results,locations,names,matcher=None):
    match=suggest if matcher is None else matcher
    rows=[]
    for result in results:
        if result.get("error"):raise RuntimeError("Vision error: "+str(result["error"]))
        tile=locations[result["file"]]
        for line in result["lines"]:
            if not isinstance(line["confidence"],(int,float)) or not 0<=line["confidence"]<=1:raise ValueError("Invalid OCR confidence")
            if line["confidence"]<.5:continue
            s=match(line["text"],names)
            if not s["name"]:continue
            rows.append(dict(name=s["name"],box=translate(line["box"],tile),
                similarity=s["alternatives"][0]["similarity"],confidence=line["confidence"],text=line["text"]))
    rows.sort(key=lambda r:(-r["similarity"],-r["confidence"],r["box"]))
    groups=[]
    for row in rows:
        matches=[i for i,g in enumerate(groups) if any(overlap(row["box"],x["box"])>=.5 for x in g)]
        if not matches:groups.append([row]);continue
        merged=[row]+[x for i in matches for x in groups[i]]
        groups=[g for i,g in enumerate(groups) if i not in matches]+[merged]
    out=[]
    for g in groups:
        g.sort(key=lambda r:(-r["similarity"],-r["confidence"]))
        best=g[0]
        names_found=sorted(set(x["name"] for x in g))
        out.append(dict(name=best["name"] if len(names_found)==1 else "",box=best["box"],
            alternatives=names_found,observations=len(g),status="review" if len(names_found)==1 else "conflict",
            text=best["text"],confirmed=False))
    return sorted(out,key=lambda r:(r["box"][1],r["box"][0]))

def evaluate(detected,reference):
    # Reference is used ONLY after inference for measuring label hits.
    buckets={r["id"]:[] for r in reference};outside=0
    for p in detected:
        if not p["name"]:continue
        l,t,r,b=p["box"];x=(l+r)*500;y=(t+b)*500
        matched=[q for q in reference if q["box"][0]<=x<q["box"][2] and q["box"][1]<=y<q["box"][3]]
        if len(matched)==1:buckets[matched[0]["id"]].append(p["name"])
        else:outside+=1
    counts=dict(scored=0,correct=0,wrong=0,abstain=0,unknown_reference_suggestions=0,outside=outside)
    for r in reference:
        seen={compact(n) for n in buckets[r["id"]]}
        exp=r["expected"]
        if exp is None:
            counts["unknown_reference_suggestions"]+=bool(seen);continue
        counts["scored"]+=1
        counts["correct" if seen=={compact(exp)} else "wrong" if seen else "abstain"]+=1
    return counts
