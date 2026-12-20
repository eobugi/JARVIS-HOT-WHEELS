"""One query description per image. No global cache of user content."""
from .body_v438 import features
from .colour_v451 import describe,match
from .retrieval_v452 import pixels
from . import markings_v448 as marks,contour_v447 as shape

def describe_once(im):
    return features(im),describe(im),pixels(im),shape.outline(im),marks.signature(im)

def compare(query,entry,parent):
    q,appearance,fingerprint,profile,marking=query
    (meta,outline,ink),desc,origin,key=entry
    if not q or not origin or origin==parent or key==fingerprint:return None
    name,source,digest,f,reviewed=meta
    parts={k:1-sum(abs(a-b) for a,b in zip(q[k],f[k]))/(2 if k=='color' else len(f[k])) for k in q}
    visual=.46*parts['color']+.32*parts['shape']+.22*parts['decals']
    contour=shape.similarity(profile,outline)
    pattern=marks.similarity(marking,ink)
    score=visual
    for v,w in [(contour,.25),(pattern,.18)]:
        if v is not None:score=(1-w)*score+w*v
    similarity=match(appearance,desc)
    return dict(variant=name,source=source,sha256=digest,reviewed=reviewed,visual=visual,
        contour=contour,pattern=pattern,appearance=similarity,score=score,combined_visual=score,
        fusion=.7*similarity+.3*score,ocr=None,views=1,**parts)
