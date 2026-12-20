"""Recover only exact full-name orphan observations, separately from original ranking."""
from .rank import identity_tokens, tokens, GENERIC
from .geometry import iou
from .evidence import FLAGS
from .ocr_diagnostics_v111 import audit
from .workflow import digest
from .transfer import encoded


def overlap(a,b):
    l,t,r,d=a; L,T,R,D=b
    return max(0,min(r,R)-max(l,L))*max(0,min(d,D)-max(t,T))/min((r-l)*(d-t),(R-L)*(D-T))


def propose(scan,report,catalog):
    d=audit(scan,report); index={}; candidates=[]; rejected=[]
    for item in catalog.names.values():index.setdefault(tuple(identity_tokens(item['name'])),[]).append(item)
    for o in d['orphans']:
        tok=tuple(identity_tokens(o['text'])); hits=index.get(tok,[])
        if o['confidence']<.8 or len(tok)<2 or len(''.join(tok))<8 or ' '.join(tokens(o['text'])) in GENERIC:continue
        if len(hits)!=1 or not hits[0]['eligible'] or hits[0]['excluded']:continue
        if any(overlap(o['box'],r['box'])>.15 for r in report['rows']):rejected.append(dict(id=o['id'],reason='existing_region_overlap'));continue
        candidates.append(dict(id=o['id'],name=hits[0]['name'],box=o['box'],confidence=o['confidence'],tile=o['tile'],confirmed=False))
    accepted=[]
    for c in sorted(candidates,key=lambda x:(-x['confidence'],x['id'])):
        if any(overlap(c['box'],b['box'])>.15 and c['name']!=b['name'] for b in candidates):rejected.append(dict(id=c['id'],reason='conflicting_name'));continue
        if any(overlap(c['box'],b['box'])>.15 for b in accepted):rejected.append(dict(id=c['id'],reason='correlated_duplicate'));continue
        accepted.append(c)
    return dict(schema='jarvis-orphan-review-v112',source_sha256=scan['source_sha256'],report_sha256=digest(encoded(report)),proposals=accepted,rejected=rejected,automatic_promotion=False,**FLAGS)
