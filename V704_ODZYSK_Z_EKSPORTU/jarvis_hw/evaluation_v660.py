"""Bounded perceptual overlap audit across queries and reference images."""
from .calibration_v610 import signatures


def audit(calibration, holdout, images, refs, *, distance=4, max_comparisons=1_000_000):
    if type(distance) is not int or not 0 <= distance <= 64:
        raise ValueError('invalid overlap distance')
    if type(max_comparisons) is not int or not 1 <= max_comparisons <= 1_000_000:
        raise ValueError('invalid overlap budget')
    a,b,refs=list(calibration),list(holdout),list(refs)
    if len(a)+len(b)>80 or len(refs)>64: raise ValueError('overlap input limit')
    n=len(a)+len(b)
    pairs=n*(n-1)//2+n*len(refs)
    if pairs*144>max_comparisons: raise ValueError('overlap comparison limit')
    cache={}
    def read(raw, expected):
        from hashlib import sha256
        actual=sha256(raw).hexdigest()
        if actual!=expected: raise ValueError('overlap hash mismatch')
        if actual not in cache: cache[actual]=signatures(raw)[1]
        return cache[actual]
    queries=[(split,r['id'],read(images[r['id']],r['source_sha256'])) for split,rows in (('calibration',a),('holdout',b)) for r in rows]
    references=[('reference',i,read(r['image'],r['sha256'])) for i,r in enumerate(refs)]
    matches=[]
    def compare(left,right):
        ls,li,x=left; rs,ri,y=right
        d,rx,fx,ry,fy=min(((u^v).bit_count(),ra,fa,rb,fb) for ra,fa,u in x for rb,fb,v in y)
        if d<=distance:
            matches.append(dict(left_split=ls,left_id=li,right_split=rs,right_id=ri,distance=d,left_rotation=rx,left_crop=fx,right_rotation=ry,right_crop=fy))
    for i,q in enumerate(queries):
        for other in queries[i+1:]: compare(q,other)
        for ref in references: compare(q,ref)
    return dict(near_matches=matches,review_required=bool(matches),comparisons=pairs*144,source_hashes_verified=True,independence_verified=False,method='rotation and central crop dHash; heuristic')
