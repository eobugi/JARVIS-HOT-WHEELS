"""Group by verified pixel identity before downstream validation."""
from collections import defaultdict

def group(pairs):
    buckets=defaultdict(list)
    for key,row in pairs: buckets[key].append(row)
    kept=[]; conflicts=duplicates=0
    for rows in buckets.values():
        if len({r['variant'].strip().casefold() for r in rows})!=1:
            conflicts+=len(rows); continue
        kept.append(dict(rows[0],reviewed=all(r.get('reviewed') is True for r in rows)))
        duplicates+=len(rows)-1
    return kept,dict(pixel_conflicts=conflicts,pixel_duplicates=duplicates,forwarded=len(kept))
