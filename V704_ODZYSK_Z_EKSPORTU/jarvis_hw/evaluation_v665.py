"""Reference-only provenance audit. Similarity is not proof of identity."""
from collections import defaultdict
from .calibration_v610 import signatures
from hashlib import sha256


def audit_references(refs, *, distance=4, max_comparisons=1_000_000):
    if type(distance) is not int or not 0 <= distance <= 64: raise ValueError('invalid distance')
    if type(max_comparisons) is not int or not 1 <= max_comparisons <= 1_000_000: raise ValueError('invalid budget')
    refs=list(refs)
    comparisons=len(refs)*(len(refs)-1)//2*144
    if len(refs)>64 or comparisons>max_comparisons: raise ValueError('reference comparison limit')
    cache={}; parents=defaultdict(set); matches=[]; conflicts=[]
    for i,r in enumerate(refs):
        digest=sha256(r['image']).hexdigest()
        if digest!=r['sha256']: raise ValueError('reference hash mismatch')
        if digest not in cache: cache[digest]=signatures(r['image'])[1]
        parents[r['parent_sha256']].add(r['collection_id'])
        for j,s in enumerate(refs[:i]):
            same_bytes=digest==s['sha256']
            d=min((u^v).bit_count() for _,_,u in cache[digest] for _,_,v in cache[s['sha256']])
            if same_bytes or d<=distance:
                row=dict(left=j,right=i,distance=d,exact=same_bytes,same_variant=r['variant']==s['variant'],same_collection=r['collection_id']==s['collection_id'])
                matches.append(row)
                if not row['same_variant'] or not row['same_collection']: conflicts.append(row)
    inconsistent=sum(len(v)>1 for v in parents.values())
    return dict(matches=matches,conflicts=conflicts,conflicting_parent_count=inconsistent,review_required=bool(conflicts or inconsistent),comparisons=comparisons,independence_verified=False)
