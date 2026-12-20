"""Exclude declared references derived from the exact query file."""
from hashlib import sha256

def exclude_parent(raw,refs):
    key=sha256(raw).hexdigest()
    kept=[r for r in refs if r.get('parent_sha256')!=key]
    return kept,len(refs)-len(kept)
