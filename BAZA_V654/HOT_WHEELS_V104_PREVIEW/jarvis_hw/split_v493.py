"""Audit declared collection and exact content separation."""
from .provenance_v490 import digest_ok

def audit(refs,queries):
    groups=set(); hashes=set()
    for r in refs:
        if not r.get('collection') or not all(digest_ok(r.get(k)) for k in ('sha256','parent_sha256')): raise ValueError('Missing reference provenance')
        groups.add(r['collection']); hashes.update((r['sha256'],r['parent_sha256']))
    if not groups: raise ValueError('Empty reference set')
    seen=set()
    for q in queries:
        d=q.get('sha256')
        if not q.get('collection') or q['collection'] in groups or not digest_ok(d) or d in hashes or d in seen: raise ValueError('Split overlap or missing provenance')
        seen.add(d)
    if not seen: raise ValueError('Empty queries')
    return dict(queries=len(seen),reference_collections=len(groups),status='declared_exact_disjoint',independence_verified=False)
