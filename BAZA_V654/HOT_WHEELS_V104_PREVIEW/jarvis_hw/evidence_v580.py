"""Experimental, read-only pairwise variant evidence. No rank or action changes."""
from math import isfinite
from .ambiguity_v575 import valid_score

def hue(v):
    return type(v) in (int,float) and isfinite(v) and v>=0

def compare_pair(a,b):
    ah,bh=a.get('hue_difference'),b.get('hue_difference')
    am,bm=a.get('badge_match'),b.get('badge_match')
    colour = ('first' if ah<bh else 'second' if bh<ah else 'equal') if hue(ah) and hue(bh) else 'unknown'
    # False does not prove a mismatch: both badges may be absent.
    marking = ('first' if am else 'second') if type(am) is bool and type(bm) is bool and am!=bm else 'unknown'
    return {'colour_preference':colour,'marking_preference':marking,
            'colour_distance_gap':abs(ah-bh) if hue(ah) and hue(bh) else None,
            'both_references_reviewed':a.get('reviewed') is True and b.get('reviewed') is True}

def inspect(row,quality_floor=.15):
    if not valid_score(quality_floor): raise ValueError('Invalid quality floor')
    opts=row.get('candidates',[]); q=row.get('crop_quality'); issues=[]
    if not valid_score(q): issues.append('crop_quality_unknown')
    elif q<quality_floor: issues.append('low_crop_quality')
    pair=compare_pair(*opts[:2]) if len(opts)>=2 else None
    if pair is None: issues.append('no_pair')
    else:
        c,m=pair['colour_preference'],pair['marking_preference']
        if c=='unknown': issues.append('colour_evidence_missing')
        if m=='unknown': issues.append('marking_not_discriminative')
        if c in ('first','second') and m in ('first','second') and c!=m: issues.append('visual_evidence_conflict')
        if not pair['both_references_reviewed']: issues.append('reference_review_missing')
    return dict(row,pairwise_evidence=pair,pairwise_issues=issues,confirmed=False,valuation_allowed=False)
