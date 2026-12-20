"""Read-only agreement across contour and marking diagnostics; not calibrated."""
from collections import Counter
from .ambiguity_v575 import valid_score
from .state_v508 import seal


def pair_scores(row, key, nested=None):
    candidates=row.get('candidates', [])[:2]
    evidence=row.get(key, [])
    if len(candidates)!=2 or not isinstance(evidence,list) or len(evidence)!=2:
        return None
    keys=[c.get('sha256') for c in candidates]
    if any(not isinstance(k,str) or not k for k in keys) or keys[0]==keys[1]: return None
    if not all(c.get('reviewed') is True for c in candidates): return None
    if not all(isinstance(e,dict) and e.get('reviewed') is True and e.get('sha256')==k for e,k in zip(evidence,keys)): return None
    if nested:
        scores=[e.get(nested,{}).get('best') if isinstance(e.get(nested),dict) else None for e in evidence]
    else: scores=[e.get('similarity') for e in evidence]
    return scores if all(valid_score(s) for s in scores) else None


def preference(scores,margin):
    if scores is None or not all(valid_score(s) for s in scores): return 'unavailable'
    if abs(scores[0]-scores[1])<=margin: return 'ambiguous'
    return 'first' if scores[0]>scores[1] else 'second'


def inspect(row,margin=.15):
    if not valid_score(margin): raise ValueError('Invalid fusion margin')
    candidates=row.get('candidates',[])[:2]
    keys=[c.get('sha256') for c in candidates]
    valid_pair=len(keys)==2 and all(isinstance(k,str) and k for k in keys) and keys[0]!=keys[1] and all(c.get('reviewed') is True for c in candidates)
    contour=[c.get('contour') for c in candidates] if valid_pair else None
    votes={'contour':preference(contour,margin),
           'chromatic':preference(pair_scores(row,'chromatic_evidence'),margin),
           'markings':preference(pair_scores(row,'vertical_evidence','comparison'),margin)}
    decisive={v for v in votes.values() if v in ('first','second')}
    if len(decisive)>1: status='conflict'
    elif not valid_pair: status='unusable_pair'
    elif 'unavailable' in votes.values(): status='incomplete'
    elif 'ambiguous' in votes.values(): status='ambiguous'
    elif decisive=={'second'}: status='rank_conflict'
    elif decisive=={'first'}: status='agreement'
    else: status='ambiguous'
    return dict(row,fusion_diagnostics=dict(votes=votes,status=status,calibrated=False,accuracy_verified=False),confirmed=False,valuation_allowed=False)


def report(result,margin=.15):
    if not valid_score(margin): raise ValueError('Invalid fusion margin')
    rows=[inspect(r,margin) for r in result.get('rows',[])]
    deferred=[inspect(r,margin) for r in result.get('deferred',[])]
    return seal(dict(result,rows=rows,deferred=deferred,fusion_summary=dict(total=len(rows)+len(deferred),status_counts=dict(Counter(r['fusion_diagnostics']['status'] for r in rows+deferred)),margin=margin,accuracy_verified=False)))
