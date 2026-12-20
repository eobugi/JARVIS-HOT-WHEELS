"""Conservative orientation-aware markings diagnostics, not identity evidence."""
from collections import Counter
from .ambiguity_v575 import valid_score

def valid_signature(s):
    return isinstance(s,(list,tuple)) and len(s)==30 and all(type(x) is int and 0<=x<=12 for x in s) and sum(s)>0

def compare(a,b):
    if not valid_signature(a) or not valid_signature(b): return None
    mirror=[x for i in range(0,30,10) for x in b[i:i+10][::-1]]
    def score(v): return sum(min(x,y) for x,y in zip(a,v))/sum(max(x,y) for x,y in zip(a,v))
    direct, reflected=score(b),score(mirror)
    return dict(direct=direct,reflected=reflected,best=max(direct,reflected),orientation='ambiguous' if direct==reflected else 'direct' if direct>reflected else 'reflected')

def assess(row,margin=.15):
    if not valid_score(margin): raise ValueError('Invalid margin')
    issues=[]; evidence=row.get('detail_evidence',[]); candidates=row.get('candidates',[])
    if len(evidence)<2 or len(candidates)<2: issues.append('insufficient_candidates')
    else:
        a,b=evidence[:2]
        if not all(isinstance(e.get('sha256'),str) and e['sha256'] and e.get('reviewed') is True and valid_score(e.get('similarity')) for e in (a,b)): issues.append('unusable_evidence')
        elif a['sha256']==b['sha256']: issues.append('shared_reference')
        elif any(e['sha256']!=c.get('sha256') for e,c in zip((a,b),candidates[:2])): issues.append('reference_mismatch')
        elif abs(a['similarity']-b['similarity'])<=margin: issues.append('ambiguous_markings')
        elif b['similarity']>a['similarity']: issues.append('rank_conflict')
    return dict(row,orientation_review_issues=issues,orientation_review_required=True,confirmed=False,valuation_allowed=False)

def summarize(rows):
    return dict(total=len(rows),issue_counts=dict(Counter(i for r in rows for i in r['orientation_review_issues'])),accuracy_verified=False)
