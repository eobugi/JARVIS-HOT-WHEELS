"""Offline experimental threshold evaluation; never changes production ranking."""
from collections import Counter
from math import isfinite

def score(x):
    return isinstance(x,(int,float)) and not isinstance(x,bool) and isfinite(x) and 0<=x<=1

def evaluate(cases, threshold):
    if not score(threshold): raise ValueError('invalid threshold')
    counts=Counter(); reasons=Counter(); seen=set()
    for c in cases:
        key=c['id']; truth=c['truth']; r=c['result']
        if not isinstance(key,str) or not key.strip() or key in seen: raise ValueError('invalid case id')
        if truth is not None and (not isinstance(truth,str) or not truth.strip()): raise ValueError('invalid truth')
        seen.add(key); counts['total']+=1
        known=truth is not None; counts['known' if known else 'unknown']+=1
        candidates=r.get('candidates',[]); top=candidates[0] if candidates else {}
        correct=known and top.get('variant')==truth
        counts['baseline_correct']+=int(correct)
        issues=[]
        if not candidates or not isinstance(top.get('variant'),str) or not top['variant'].strip(): issues.append('missing_candidate')
        if r.get('quality_review_ready') is not True: issues.append('review_not_ready')
        if not score(top.get('combined')): issues.append('invalid_score')
        elif top['combined']<threshold: issues.append('below_threshold')
        if issues:
            counts['withheld']+=1; counts['withheld_correct']+=int(correct); reasons.update(issues)
        else:
            counts['accepted']+=1
            counts['accepted_correct' if correct else ('wrong_known' if known else 'wrong_unknown')]+=1
    def ratio(a,b): return counts[a]/counts[b] if counts[b] else None
    keys=('total','known','unknown','baseline_correct','withheld','withheld_correct','accepted','accepted_correct','wrong_known','wrong_unknown')
    return dict(**{k:counts[k] for k in keys},precision=ratio('accepted_correct','accepted'),coverage=ratio('accepted','total'),known_recall=ratio('accepted_correct','known'),unknown_false_accept_rate=ratio('wrong_unknown','unknown'),reasons=dict(sorted(reasons.items())),threshold=threshold,calibrated=False,independence_verified=False)

def sweep(cases, thresholds):
    cases=list(cases); thresholds=list(thresholds)
    if not thresholds or any(not score(t) for t in thresholds): raise ValueError('invalid thresholds')
    return [evaluate(cases,t) for t in sorted(set(thresholds))]

def compare_splits(calibration, holdout, thresholds):
    """Reject overlap in declared case and collection IDs; not proof of independence."""
    calibration=list(calibration); holdout=list(holdout)
    def identities(rows):
        ids=set(); groups=set()
        for r in rows:
            for k in ('id','collection_id'):
                if not isinstance(r.get(k),str) or not r[k].strip(): raise ValueError('missing provenance')
            if r['id'] in ids: raise ValueError('duplicate case')
            ids.add(r['id']); groups.add(r['collection_id'])
        return ids,groups
    a,b=identities(calibration),identities(holdout)
    if a[0]&b[0] or a[1]&b[1]: raise ValueError('declared split overlap')
    if not calibration or not holdout: raise ValueError('empty split')
    return dict(calibration=sweep(calibration,thresholds),holdout_count=len(holdout),holdout_evaluated=False,independence_verified=False,calibrated=False)
