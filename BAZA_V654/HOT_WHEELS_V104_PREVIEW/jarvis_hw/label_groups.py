"""V43: group overlapping horizontal reads of the same printed line, not packages."""
from .evidence import validate_observations
from .spatial import union
from .rank import key, tokens, GENERIC

def same_line(a,b):
    x,y,r,d=a['box']; X,Y,R,D=b['box']; h=d-y; H=D-Y
    horiz=max(0,min(r,R)-max(x,X)); vert=max(0,min(d,D)-max(y,Y))
    return (horiz>=.60*min(r-x,R-X) and vert>=.55*min(h,H)
            and abs((y+d-Y-D)/2)<=.60*max(h,H) and .35<=h/H<=2.85)

def group(scan):
    obs=validate_observations(scan); clusters=[]; unassigned=[]; valid=[]
    for i,raw in enumerate(obs,1):
        o=dict(raw,id=f'O{i:05d}'); x,y,r,d=o['box']; t=' '.join(tokens(o['text']))
        reason=('low_confidence' if o['confidence']<.5 else 'vertical_or_square' if (r-x)*scan['width']<1.6*(d-y)*scan['height'] else 'generic_or_short' if t in GENERIC or len(key(o['text']))<6 else None)
        if reason: unassigned.append(dict(o,reason=reason))
        else: valid.append(o)
    # Broadest reads seed clusters. Complete link avoids bridging across neighbors.
    for o in sorted(valid,key=lambda a:(-(a['box'][2]-a['box'][0]),a['box'][1],a['id'])):
        hits=[c for c in clusters if all(same_line(o,a) for a in c)]
        if len(hits)==1: hits[0].append(o)
        elif len(hits)>1: unassigned.append(dict(o,reason='ambiguous_line'))
        else: clusters.append([o])
    clusters.sort(key=lambda c:(union([o['box'] for o in c])[1],union([o['box'] for o in c])[0]))
    return [(f'L{i:04d}',union([o['box'] for o in c]),sorted(c,key=lambda o:o['id'])) for i,c in enumerate(clusters,1)],unassigned
