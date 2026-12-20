"""Local pre-curation: remove query leakage before downstream recognition."""
from hashlib import sha256
from .query_v497 import identity
from .provenance_v490 import validate
from .budget_v495 import bounded
from .resources_v500 import preflight

def prepare(raw, refs):
    query = identity(raw)
    parent = sha256(raw).hexdigest()
    refs, pixels = preflight(refs)
    kept = []; removed_parent = removed_pixels = 0
    for r in refs:
        key = validate(r)
        if parent in (r['parent_sha256'], r['sha256']):
            removed_parent += 1
        elif key == query:
            removed_pixels += 1
        else:
            kept.append(r)
    return kept, dict(input_references=len(refs), input_pixels=pixels,
                      excluded_parent=removed_parent, excluded_pixels=removed_pixels)
