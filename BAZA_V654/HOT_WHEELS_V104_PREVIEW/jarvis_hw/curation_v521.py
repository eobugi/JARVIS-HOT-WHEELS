"""Use cached headers before verified pixel grouping."""
from hashlib import sha256
from .preflight_v520 import inspect
from .provenance_v490 import validate,digest_ok
from .query_v497 import identity

def prepare(raw,refs):
    query=identity(raw); parent=sha256(raw).hexdigest()
    rows,headers=inspect(refs); cache={}; kept=[]; p=q=hits=0
    for r in rows:
        if not isinstance(r.get('variant'),str) or not r['variant'].strip(): raise ValueError('Missing variant')
        if not digest_ok(r.get('parent_sha256')): raise ValueError('Unverified parent format')
        digest=r['sha256']
        if digest in cache: key=cache[digest]; hits+=1
        else: key=cache[digest]=validate(r)
        if parent in (r['parent_sha256'],digest): p+=1
        elif key==query: q+=1
        else: kept.append((key,r))
    return kept,dict(headers,input_references=len(rows),excluded_parent=p,excluded_pixels=q,identity_decodes=len(cache),identity_reuses=hits)
