"""Conservative variant review; normalized labels are not catalog identities."""
import unicodedata
from math import isfinite

def label(value):
    if not isinstance(value,str): return ''
    return ' '.join(unicodedata.normalize('NFKC',value).casefold().split())

def valid_score(value):
    return type(value) in (int,float) and isfinite(value) and 0<=value<=1

def assess(row,margin=.08):
    if not valid_score(margin): raise ValueError('Invalid review margin')
    opts=row.get('candidates',[])
    issues=[]
    names=[label(c.get('variant')) for c in opts]
    scores=[c.get('combined') for c in opts]
    if not all(names) or len(set(names))!=len(names): issues.append('label_collision')
    if not all(valid_score(s) for s in scores): issues.append('invalid_score')
    elif any(a<b for a,b in zip(scores,scores[1:])): issues.append('invalid_order')
    elif len(scores)<2: issues.append('insufficient_comparison')
    else:
        if scores[0]-scores[1]<margin: issues.append('close_scores')
        if scores[0]==scores[1]==1: issues.append('saturated_scores')
    if opts:
        p=opts[0].get('colour_penalty')
        if p is not None:
            if not valid_score(p): issues.append('invalid_colour_evidence')
            elif p>=.06: issues.append('colour_conflict')
        if opts[0].get('reviewed') is not True: issues.append('unreviewed_reference')
    return dict(row,variant_review_issues=issues,variant_review_required=True,confirmed=False,valuation_allowed=False)
