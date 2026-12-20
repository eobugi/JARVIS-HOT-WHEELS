"""Offline evaluation of proposed identities, not a recognizer.
Ground truth stays separate from the predictor. Source groups must be curated by operator.
No automatic identity or field validation. No file writes.
"""
from dataclasses import dataclass
from pathlib import Path
import hashlib, io
from collections import Counter
from PIL import Image, ImageOps

MAX_TOTAL_PIXELS=24_000_000

@dataclass(frozen=True)
class Sample:
    id: str
    role: str  # reference or query
    file: str
    sha256: str
    source_group: str
    model: str
    variant: str
    medium: str
    condition: str

def load_image(root, s):
    root=Path(root).resolve(strict=True)
    rel=Path(s.file)
    if rel.is_absolute() or '..' in rel.parts or not rel.parts:
        raise ValueError('Unsafe image path')
    p=root
    for part in rel.parts:
        p=p/part
        if p.is_symlink(): raise ValueError('Symlink')
    if not p.is_file() or p.stat().st_size>30_000_000:
        raise ValueError('Invalid file size/type')
    raw=p.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=s.sha256:
        raise ValueError('Image checksum mismatch')
    with Image.open(io.BytesIO(raw)) as im:
        if min(im.size)<32 or im.width*im.height>24_000_000 or getattr(im,'n_frames',1)!=1:
            raise ValueError('Invalid image dimensions or frames')
        image=ImageOps.exif_transpose(im).convert('RGB')
    pixels=hashlib.sha256(str(image.size).encode()+b'\0'+image.tobytes()).hexdigest()
    return image,pixels

def prepare(root,samples):
    """1-2: validate labels, separate sessions, reject exact pixel/byte reuse.
    Source groups must include same physical item/photo derivatives.
    """
    if not 3<=len(samples)<=128: raise ValueError('Sample count outside pilot')
    ids=set(); groups={}; imgs={}; hashes=set(); pixelhashes=set(); identity={}
    reference=[]; query=[]; total_pixels=0
    for s in samples:
        if not isinstance(s,Sample) or any(not isinstance(v,str) or not v.strip() for v in vars(s).values()):
            raise ValueError('Invalid sample metadata')
        if s.id in ids or s.role not in {'reference','query'} or s.medium not in {'body','package'}:
            raise ValueError('Invalid or duplicate sample')
        if groups.setdefault(s.source_group,s.role)!=s.role:
            raise ValueError('Source-group leakage across splits')
        if identity.setdefault(s.variant,s.model)!=s.model:
            raise ValueError('Variant has inconsistent model')
        im,pixels=load_image(root,s)
        total_pixels+=im.width*im.height
        if total_pixels>MAX_TOTAL_PIXELS: raise ValueError("Aggregate pixel budget exceeded")
        if s.sha256 in hashes or pixels in pixelhashes:
            raise ValueError('Duplicate bytes or oriented RGB pixels')
        ids.add(s.id); hashes.add(s.sha256); pixelhashes.add(pixels); imgs[s.id]=im
        (reference if s.role=='reference' else query).append(s)
    if len(reference)>64 or len({s.variant for s in reference})<2 or not query:
        raise ValueError('Need competing references and independent queries')
    return reference,query,imgs

def _metric(rows):
    n=len(rows); known=[r for r in rows if r['known_variant']]
    unknown=[r for r in rows if not r['known_variant']]
    accepted=[r for r in rows if r['suggested']]
    model_known=[r for r in rows if r['known_model']]
    def rate(a,b): return a/b if b else None
    return dict(n=n,known_variant=len(known),unknown_variant=len(unknown),suggested=len(accepted),
                coverage=rate(len(accepted),n),
                variant_correct=sum(r['variant_correct'] for r in rows),
                variant_precision=rate(sum(r['variant_correct'] for r in accepted),len(accepted)),
                known_variant_recall=rate(sum(r['variant_correct'] for r in known),len(known)),
                unknown_model_suggestion_rate=rate(sum(r["suggested"] for r in rows if not r["known_model"]),n-len(model_known)),
                model_precision=rate(sum(r["model_correct"] for r in accepted),len(accepted)),
                known_model_recall=rate(sum(r['model_correct'] for r in model_known),len(model_known)),
                unknown_variant_suggestion_rate=rate(sum(r['suggested'] for r in unknown),len(unknown)),
                known_top3_retrieval=rate(sum(r['top3_hit'] for r in known),len(known)),
                statuses=dict(Counter(r['status'] for r in rows)))

def evaluate(root,samples,predictor):
    """3-5: blind input, separate model/variant outcomes, grouped metrics.
    Predictor receives only image, medium and reference views, never truth metadata.
    It returns {status, candidates:[variant ids]} in ranking order.
    """
    refs,queries,imgs=prepare(root,samples)
    rows=[]
    for q in queries:
        eligible=[s for s in refs if s.medium==q.medium]
        variants={s.variant:s.model for s in eligible}
        if len(variants)<2:
            raise ValueError('Insufficient same-medium reference competitors')
        # Opaque reference ids; only known bank labels are visible.
        bank=[(s.variant,'ref'+str(i),imgs[s.id].copy()) for i,s in enumerate(eligible)]
        out=predictor(imgs[q.id].copy(),q.medium,bank)
        if not isinstance(out,dict) or not isinstance(out.get('status'),str) or not out['status'] or not isinstance(out.get('candidates'),list):
            raise ValueError('Invalid predictor output')
        cand=out['candidates']
        if any(not isinstance(v,str) or v not in variants for v in cand) or len(cand)!=len(set(cand)):
            raise ValueError('Invalid candidate list')
        suggested=out['status']=='review_candidate'
        if suggested and not cand: raise ValueError('Suggestion without candidate')
        top=cand[0] if cand else None
        rows.append(dict(id=q.id,medium=q.medium,condition=q.condition,status=out['status'],
                         known_variant=q.variant in variants,known_model=q.model in variants.values(),
                         suggested=suggested,top_variant=top,
                         variant_correct=bool(suggested and top==q.variant),
                         model_correct=bool(suggested and variants.get(top)==q.model),
                         top3_hit=q.variant in cand[:3]))
    return dict(overall=_metric(rows),by_condition={k:_metric([r for r in rows if r['condition']==k]) for k in sorted({r['condition'] for r in rows})},
                by_medium={k:_metric([r for r in rows if r['medium']==k]) for k in sorted({r['medium'] for r in rows})},
                rows=rows,reference_source_groups=len({s.source_group for s in refs}),query_source_groups=len({s.source_group for s in queries}),identity_confirmed=False,field_accuracy_certified=False,
                source_independence_operator_declared=True)

def part5_predictor(regions):
    """Explicit development adapter, fixed query-space regions, no production dependency."""
    import HW_V709_LOCAL_MARKS_DRAFT as m
    from HW_V709_ROBUST_VIEW_DRAFT import View
    m.region_bounds(regions)
    def predict(image,medium,bank):
        result=m.rank(image,medium,[View(v,i,medium,im) for v,i,im in bank],regions)
        return dict(status=result['status'],candidates=[c['variant'] for c in result['candidates']])
    return predict

def part6_predictor(image,medium,bank):
    """Optional real part6 adapter; requires installed cv2, body only, no OCR inputs."""
    from HW_V709_AUTO_DETAILS_DRAFT import recognize
    from HW_V709_ROBUST_VIEW_DRAFT import View
    result=recognize(image,medium,[View(v,i,medium,im) for v,i,im in bank])
    return dict(status=result['status'],candidates=[c['variant'] for c in result.get('visual',{}).get('candidates',[])])

def main(argv=None):
    import argparse,json
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root',required=True,type=Path)
    p.add_argument('--manifest',required=True,type=Path)
    p.add_argument('--engine',choices=['part5','part6'],required=True)
    a=p.parse_args(argv)
    if a.manifest.is_symlink() or not a.manifest.is_file() or a.manifest.stat().st_size>1_000_000:
        raise ValueError('Invalid manifest')
    data=json.loads(a.manifest.read_text())
    samples=[Sample(**row) for row in data['samples']]
    if a.engine=='part5':
        from HW_V709_LOCAL_MARKS_DRAFT import Region
        predictor=part5_predictor([Region(**item) for item in data['regions']])
    else:
        if any(s.medium!='body' for s in samples if s.role=='query'):
            raise ValueError('Part6 supports body queries only')
        predictor=part6_predictor
    result=evaluate(a.root,samples,predictor)
    result['engine']=a.engine
    print(json.dumps(result,ensure_ascii=False,indent=2))

if __name__=='__main__':
    main()
