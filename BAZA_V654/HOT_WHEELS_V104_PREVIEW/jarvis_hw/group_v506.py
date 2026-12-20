"""Conservative byte-level grouping before further image decoding."""
from collections import defaultdict

def group(refs):
    buckets = defaultdict(list)
    for r in refs:
        buckets[r['sha256']].append(r)
    kept=[]; conflicts=duplicates=0
    for rows in buckets.values():
        if len({r['variant'].strip().casefold() for r in rows}) != 1:
            conflicts += len(rows); continue
        first=dict(rows[0]); first['reviewed']=all(r.get('reviewed') is True for r in rows)
        kept.append(first); duplicates += len(rows)-1
    return kept, dict(byte_conflicts=conflicts, byte_duplicates=duplicates, forwarded=len(kept))
