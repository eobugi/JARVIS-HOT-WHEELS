"""Fail closed when ranked evidence is inconsistent."""
from math import isfinite
from .review_v482 import review

def inspect(row, conflicts=()):
    opts=row.get('candidates',[])
    def reject(reason):
        return dict(row,review_state=reason,confirmed=False,valuation_allowed=False)
    if any(not isinstance(x.get('combined'),(int,float)) or not isfinite(x['combined']) or not 0<=x['combined']<=1 for x in opts):
        return reject('invalid_evidence')
    names=[str(x.get('variant','')).strip().casefold() for x in opts]
    if any(not n for n in names) or len(set(names))!=len(names): return reject('invalid_variants')
    if any(a['combined']<b['combined'] for a,b in zip(opts,opts[1:])): return reject('invalid_order')
    if any(x.get('sha256') in conflicts for x in opts): return reject('reference_conflict')
    return review(row)
