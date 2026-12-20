"""Quarantine pixel-identical conflicting labels; deduplicate same labels."""
from .provenance_v490 import validate
from collections import defaultdict

def curate(records,parent):
    groups=defaultdict(list); excluded=0
    for i,r in enumerate(records):
        if i>=64: raise ValueError('Reference count limit')
        key=validate(r)
        if parent in (r['parent_sha256'],r['sha256']): excluded+=1; continue
        groups[key].append(r)
    kept=[]; conflicts=duplicates=0
    for rows in groups.values():
        names={r['variant'].strip().casefold() for r in rows}
        if len(names)>1:
            conflicts+=len(rows); continue
        # Never promote unreviewed duplicate evidence to reviewed.
        first=dict(rows[0]); first['reviewed']=all(r.get('reviewed') is True for r in rows)
        kept.append(first); duplicates+=len(rows)-1
    return kept,dict(excluded_self=excluded,conflicting_references=conflicts,duplicate_references=duplicates,kept=len(kept))
