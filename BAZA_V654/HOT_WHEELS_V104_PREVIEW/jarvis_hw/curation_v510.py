"""Per-scan pixel identity reuse, with metadata validation on every row."""
from hashlib import sha256
from .provenance_v490 import validate, digest_ok
from .query_v497 import identity
from .resources_v500 import preflight

def prepare(raw, refs):
    query=identity(raw); parent=sha256(raw).hexdigest()
    refs,pixels=preflight(refs)
    cache={}; kept=[]; removed_parent=removed_pixels=hits=0
    for r in refs:
        if not isinstance(r.get('variant'),str) or not r['variant'].strip():
            raise ValueError('Missing variant')
        if not digest_ok(r.get('parent_sha256')): raise ValueError('Unverified parent format')
        digest=sha256(r['image']).hexdigest()
        if digest!=r.get('sha256'): raise ValueError('Reference digest mismatch')
        if digest in cache:
            key=cache[digest]; hits+=1
        else:
            key=cache[digest]=validate(r)
        if parent in (r['parent_sha256'],digest): removed_parent+=1
        elif key==query: removed_pixels+=1
        else: kept.append(r)
    return kept, dict(input_references=len(refs),input_pixels=pixels,
        excluded_parent=removed_parent,excluded_pixels=removed_pixels,
        identity_decodes=len(cache),identity_reuses=hits)
