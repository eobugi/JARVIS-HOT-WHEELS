"""Experimental translation-tolerant marking evidence; not perspective correction."""
from collections import Counter
from .detail_v620 import valid_signature, compare
from .ambiguity_v575 import valid_score


def shifted(s, dx, dy):
    if not valid_signature(s) or type(dx) is not int or type(dy) is not int or abs(dx)>1 or abs(dy)>1:
        raise ValueError('Invalid signature or shift')
    out=[0]*30
    for y in range(3):
        for x in range(10):
            if 0<=x+dx<10 and 0<=y+dy<3:
                out[(y+dy)*10+x+dx]=s[y*10+x]
    return out


def compare_shifted(a,b):
    if not valid_signature(a) or not valid_signature(b): return None
    direct=compare(a,b)['best']
    best=direct; offset=(0,0)
    for dx,dy in ((-1,0),(1,0),(0,-1),(0,1)):
        v=shifted(b,dx,dy)
        if not sum(v): continue
        # Penalize markings lost outside the grid; no reward for cropping them away.
        score=compare(a,v)['best']*sum(v)/sum(b)
        if score>best: best,offset=score,(dx,dy)
    return dict(baseline=direct,best=best,offset=offset,gain=best-direct)


def assess(row, query, bank, margin=.15):
    if not valid_score(margin): raise ValueError('Invalid margin')
    evidence=[]
    for c in row.get('candidates',[]):
        key=c.get('sha256'); ref=bank.get(key) if isinstance(key,str) else None
        evidence.append(dict(sha256=key,reviewed=c.get('reviewed') is True,comparison=compare_shifted(query,ref)))
    issues=[]
    if len(evidence)<2: issues.append('insufficient_candidates')
    else:
        a,b=evidence[:2]
        if not all(e['reviewed'] and e['comparison'] is not None for e in (a,b)): issues.append('unusable_evidence')
        elif a['sha256']==b['sha256']: issues.append('shared_reference')
        else:
            x,y=a['comparison'],b['comparison']
            if any(e['gain']>margin for e in (x,y)): issues.append('crop_sensitive')
            if abs(x['best']-y['best'])<=margin: issues.append('ambiguous_shifted_markings')
            elif y['best']>x['best']: issues.append('shifted_rank_conflict')
    return dict(row,shift_evidence=evidence,shift_issues=issues,confirmed=False,valuation_allowed=False)


def summarize(rows):
    return dict(total=len(rows),issue_counts=dict(Counter(i for r in rows for i in r['shift_issues'])),accuracy_verified=False,perspective_verified=False)
