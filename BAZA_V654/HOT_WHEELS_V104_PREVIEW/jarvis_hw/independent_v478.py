"""Explicit collection provenance and disjoint split checking."""
def validate_split(reference_collections,queries):
    refs=set(reference_collections); seen=set()
    if not refs or any(not x for x in refs):raise ValueError('Missing reference collection')
    for q in queries:
        group=q.get('collection'); digest=q.get('sha256')
        if not group or not digest or group in refs or digest in seen:raise ValueError('Missing or overlapping provenance')
        seen.add(digest)
    if not seen:raise ValueError('Empty evaluation')
    return len(seen)
