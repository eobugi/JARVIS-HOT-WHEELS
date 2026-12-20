"""Paired exact-line metrics; unknown labels excluded, no automatic rank promotion."""
from .study_seal_v196 import check
from .study_capture_v197 import load
from .transcription_v183 import strict_text
from .evidence import FLAGS

def measure(ref,lines):
    rows=ref['regions'];assigned={r['id']:[] for r in rows};unassigned=0
    for line in lines:
        l,t,r,b=line['box'];x=(l+r)/2;y=(t+b)/2
        targets=[a['id'] for a in rows if a['box'][0]<=x<=a['box'][2] and a['box'][1]<=y<=a['box'][3]]
        if len(targets)==1:assigned[targets[0]].append(line['text'])
        else:unassigned+=1
    return dict(hits={a['id']:any(strict_text(s)==strict_text(a['expected']) for s in assigned[a['id']]) for a in rows if a['expected'] is not None},with_text=sum(bool(assigned[a['id']]) for a in rows if a['expected'] is not None),unknown=sum(a['expected'] is None for a in rows),unassigned=unassigned)

def compare(plan,anchor,sealed,seal_hash,pairs,captures):
    check(plan,anchor,sealed,seal_hash,pairs)
    if len(captures)!=len(pairs):raise ValueError('Incomplete paired cohort')
    photos=[];modes=set();versions={'tesseract':set(),'vision':set()}
    for i,(_,ref) in enumerate(pairs):
        a,al=load(sealed,seal_hash,i,'tesseract',captures[i][0]);b,bl=load(sealed,seal_hash,i,'vision',captures[i][1]);modes.update((a['mode'],b['mode']))
        versions['tesseract'].add((a['engine_version'],a['platform']));versions['vision'].add((b['engine_version'],b['platform']))
        x,y=measure(ref,al),measure(ref,bl);h=x['hits'];j=y['hits']
        photos.append(dict(index=i,labels=len(h),baseline_exact=sum(h.values()),trial_exact=sum(j.values()),gained=sum(j[k] and not h[k] for k in h),lost=sum(h[k] and not j[k] for k in h),baseline=x,trial=y))
    if len(modes)!=1 or any(len(v)!=1 for v in versions.values()):raise ValueError('Mixed fixture/provenance or engine versions')
    totals={k:sum(p[k] for p in photos) for k in ('labels','baseline_exact','trial_exact','gained','lost')}
    return dict(schema='jarvis-study-score-v198',seal_sha256=seal_hash,mode=next(iter(modes)),kind=sealed['kind'],photos=photos,totals=totals,independence_verified=False,recognition_accuracy_measured=False,automatic_promotion=False,**FLAGS)
