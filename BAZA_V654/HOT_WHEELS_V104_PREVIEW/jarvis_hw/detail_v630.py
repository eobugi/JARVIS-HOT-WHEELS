"""Experimental affine grid diagnostics, not calibrated perspective recovery."""
from collections import Counter
from .detail_v620 import valid_signature, compare
from .ambiguity_v575 import valid_score


def warp(s, scale=1, shear=0):
    if not valid_signature(s) or scale not in (.8,1,1.2) or shear not in (-.5,0,.5):
        raise ValueError('Invalid grid transform')
    out=[0.0]*30
    for y in range(3):
        for x in range(10):
            target=(x-4.5)*scale+4.5+shear*(y-1)
            lo=int(target//1); frac=target-lo
            for j,w in ((lo,1-frac),(lo+1,frac)):
                if 0<=j<10: out[y*10+j]+=s[y*10+x]*w
    return out


def affine_compare(a,b):
    if not valid_signature(a) or not valid_signature(b): return None
    direct=compare(a,b)['best']; best=direct; transform=(1,0,False); retained=1.0
    for mirrored in (False,True):
        ref=[x for i in range(0,30,10) for x in b[i:i+10][::-1]] if mirrored else b
        for scale in (.8,1,1.2):
            for shear in (-.5,0,.5):
                if scale==1 and shear==0: continue
                v=warp(ref,scale,shear); mass=sum(v)/sum(ref)
                score=sum(min(x,y) for x,y in zip(a,v))/sum(max(x,y) for x,y in zip(a,v))*mass
                if score>best+1e-12: best,transform,retained=score,(scale,shear,mirrored),mass
    return dict(baseline=direct,best=best,gain=best-direct,transform=transform,retained=retained)


def assess(row,query,bank,margin=.15):
    if not valid_score(margin): raise ValueError('Invalid margin')
    evidence=[]
    for c in row.get('candidates',[])[:2]:
        key=c.get('sha256'); ref=bank.get(key) if isinstance(key,str) else None
        evidence.append(dict(sha256=key,reviewed=c.get('reviewed') is True,comparison=affine_compare(query,ref)))
    issues=[]
    if len(evidence)<2: issues.append('insufficient_candidates')
    elif not all(e['reviewed'] and e['comparison'] is not None for e in evidence): issues.append('unusable_evidence')
    elif evidence[0]['sha256']==evidence[1]['sha256']: issues.append('shared_reference')
    else:
        a,b=[e['comparison'] for e in evidence]
        if max(a['gain'],b['gain'])>margin: issues.append('affine_sensitive')
        if abs(a['best']-b['best'])<=margin: issues.append('ambiguous_affine_markings')
        elif b['best']>a['best']: issues.append('affine_rank_conflict')
    return dict(row,affine_evidence=evidence,affine_issues=issues,confirmed=False,valuation_allowed=False)


def summarize(rows):
    return dict(total=len(rows),issue_counts=dict(Counter(i for r in rows for i in r['affine_issues'])),accuracy_verified=False,perspective_verified=False)
