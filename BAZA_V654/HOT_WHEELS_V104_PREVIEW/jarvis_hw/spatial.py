"""V30: automatic text-region grouping, not package detection or a car count."""
from .evidence import validate_observations
from .rank import key,ratio,GENERIC,tokens

def area(b): return (b[2]-b[0])*(b[3]-b[1])
def overlap(a,b):
    inter=max(0,min(a[2],b[2])-max(a[0],b[0]))*max(0,min(a[3],b[3])-max(a[1],b[1]))
    return inter/min(area(a),area(b))
def union(boxes): return [min(b[0] for b in boxes),min(b[1] for b in boxes),max(b[2] for b in boxes),max(b[3] for b in boxes)]
def compatible(a,b):
    # Avoid merging different neighboring labels and transitive chains.
    return overlap(a['box'],b['box'])>=.65 and ratio(key(a['text']),key(b['text']))>=.75

def auto_regions(scan):
    obs=validate_observations(scan); groups=[]; unassigned=[]
    for i,o in enumerate(obs):
        o=dict(o,id=f'O{i+1:05d}')
        if o['confidence']<.5 or len(key(o['text']))<6 or ' '.join(tokens(o['text'])) in GENERIC:
            unassigned.append(dict(o,reason='low_confidence_or_generic')); continue
        groups.append([o])
    # Complete-link merge with deterministic ordering; distinct non-overlapping labels stay separate.
    clusters=[]
    for g in sorted(groups,key=lambda g:(g[0]['box'][1],g[0]['box'][0],g[0]['id'])):
        hits=[c for c in clusters if all(compatible(g[0],a) for a in c)]
        if len(hits)==1: hits[0].extend(g)
        else: clusters.append(g)
    return [(f'L{i+1:04d}',union([o['box'] for o in c]),c) for i,c in enumerate(clusters)],unassigned
