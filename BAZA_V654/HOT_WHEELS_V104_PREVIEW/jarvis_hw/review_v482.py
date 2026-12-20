"""Fail closed for invalid or conflicting proposal evidence."""
from math import isfinite
from .reject_v477 import gate

def review(row):
    options=row.get('candidates',[])
    if any(not isinstance(r.get('combined'),(int,float)) or not isfinite(r['combined']) or not 0<=r['combined']<=1 for r in options):
        return dict(row,review_state='invalid_evidence',confirmed=False,valuation_allowed=False)
    out=gate(row)
    if options and options[0].get('colour_penalty',0)>=.06:
        out['review_state']='colour_conflict'
    out['margin']=options[0]['combined']-options[1]['combined'] if len(options)>1 else 0.
    return out
