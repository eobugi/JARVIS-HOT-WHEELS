"""Strict experimental evaluation provenance. No inference or external access."""
from hashlib import sha256
from .calibration_v600 import audit_splits
from .preflight_v520 import inspect as preflight


def prepare(calibration, holdout, images, refs):
    a,b=list(calibration),list(holdout)
    if len(a)+len(b)>80: raise ValueError('evaluation case limit')
    audit_splits(a,b)
    refs,_=preflight(refs)
    if not refs: raise ValueError('empty reference bank')
    groups={r['collection_id'] for r in a+b}
    digests={r['source_sha256'] for r in a+b}
    if len(digests)!=len(a)+len(b): raise ValueError('duplicate source within split')
    for r in refs:
        group=r.get('collection_id'); parent=r.get('parent_sha256')
        for field in ('source','variant'):
            if not isinstance(r.get(field),str) or not r[field].strip(): raise ValueError('missing reference '+field)
        if not isinstance(group,str) or not group or group.strip()!=group: raise ValueError('reference collection missing')
        if not isinstance(parent,str) or len(parent)!=64 or any(c not in '0123456789abcdef' for c in parent): raise ValueError('reference parent missing or invalid')
        if group in groups or parent in digests or r['sha256'] in digests: raise ValueError('reference/query overlap')
    total=0
    for r in a+b:
        raw=images.get(r['id'])
        if not isinstance(raw,bytes) or not raw or len(raw)>20_000_000: raise ValueError('missing or oversized query image')
        total+=len(raw)
        if total>100_000_000: raise ValueError('aggregate query byte limit')
        if sha256(raw).hexdigest()!=r['source_sha256']: raise ValueError('source hash mismatch')
    return a,b,refs
