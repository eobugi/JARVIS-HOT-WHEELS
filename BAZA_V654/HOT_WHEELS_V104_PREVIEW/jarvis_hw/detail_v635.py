"""Experimental two-axis grid diagnostics; no identity or perspective proof."""
from collections import Counter
from .detail_v620 import valid_signature
from .detail_v630 import affine_compare
from .ambiguity_v575 import valid_score


def transform(s, sx=1, sy=1, dy=0):
    if not valid_signature(s) or sx not in (.8,1,1.2) or sy not in (.8,1,1.2) or dy not in (-.5,0,.5):
        raise ValueError('Invalid transform')
    out=[0.0]*30
    for y in range(3):
        for x in range(10):
            u=(x-4.5)*sx+4.5; v=(y-1)*sy+1+dy
            i=int(u//1); j=int(v//1)
            for xx,wx in ((i,1-u+i),(i+1,u-i)):
                for yy,wy in ((j,1-v+j),(j+1,v-j)):
                    if 0<=xx<10 and 0<=yy<3:
                        out[yy*10+xx]+=s[y*10+x]*wx*wy
    return out


def compare(a,b):
    base=affine_compare(a,b)
    if base is None: return None
    best=base['best']; chosen=None; retained=base['retained']
    for mirrored in (False,True):
        ref=[x for i in range(0,30,10) for x in b[i:i+10][::-1]] if mirrored else b
        for sx in (.8,1,1.2):
            for sy in (.8,1,1.2):
                for dy in (-.5,0,.5):
                    if sy==1 and dy==0: continue
                    w=transform(ref,sx,sy,dy)
                    coverage=sum(w)/sum(ref)
                    score=sum(min(x,y) for x,y in zip(a,w))/sum(max(x,y) for x,y in zip(a,w))*coverage
                    if score>best+1e-12:
                        best,chosen,retained=score,(sx,sy,dy,mirrored),coverage
    return dict(baseline=base['best'],best=best,gain=best-base['best'],transform=chosen,retained=retained)


def assess(row,query,bank,margin=.15):
    if not valid_score(margin): raise ValueError('Invalid margin')
    evidence=[]
    for c in row.get('candidates',[])[:2]:
        key=c.get('sha256'); ref=bank.get(key) if isinstance(key,str) else None
        evidence.append(dict(sha256=key,reviewed=c.get('reviewed') is True,comparison=compare(query,ref)))
    issues=[]
    if len(evidence)<2: issues.append('insufficient_candidates')
    elif not all(e['reviewed'] and e['comparison'] is not None for e in evidence): issues.append('unusable_evidence')
    elif evidence[0]['sha256']==evidence[1]['sha256']: issues.append('shared_reference')
    else:
        a,b=[e['comparison'] for e in evidence]
        if max(a['gain'],b['gain'])>margin: issues.append('vertical_transform_sensitive')
        if min(a['retained'],b['retained'])<.8: issues.append('low_retained_mass')
        if abs(a['best']-b['best'])<=margin: issues.append('ambiguous_vertical_markings')
        elif b['best']>a['best']: issues.append('vertical_rank_conflict')
    return dict(row,vertical_evidence=evidence,vertical_issues=issues,confirmed=False,valuation_allowed=False)


def summarize(rows):
    return dict(total=len(rows),issue_counts=dict(Counter(i for r in rows for i in r['vertical_issues'])),accuracy_verified=False,perspective_verified=False)
