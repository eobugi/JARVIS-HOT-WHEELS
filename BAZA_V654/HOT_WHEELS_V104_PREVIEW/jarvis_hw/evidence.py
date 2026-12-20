"""V28: auditable positional evidence and conservative multi-read reconciliation."""
from collections import defaultdict
from math import isfinite
from hashlib import sha256
import json
from .rank import key, tokens, GENERIC

FLAGS={'physical_count_confirmed':False,'variant_confirmed':False,'pricing_approved':False}
def box_valid(b):
    return isinstance(b,(list,tuple)) and len(b)==4 and all(type(x) in (int,float) and isfinite(x) and 0<=x<=1 for x in b) and b[0]<b[2] and b[1]<b[3]
def validate_observations(scan):
    if scan.get('schema')!='jarvis-label-scan-v1' or any(scan.get(k) is not False for k in FLAGS): raise ValueError('Unsafe scan schema or flags')
    digest=scan.get('source_sha256','')
    if not isinstance(digest,str) or len(digest)!=64 or any(c not in '0123456789abcdef' for c in digest): raise ValueError('Invalid photo hash')
    if any(type(scan.get(k)) is not int or scan[k]<=0 for k in ('width','height')): raise ValueError('Invalid dimensions')
    obs=scan.get('observations')
    if not isinstance(obs,list) or len(obs)>10000: raise ValueError('Invalid observations')
    for i,o in enumerate(obs):
        if not isinstance(o,dict) or not isinstance(o.get('text'),str) or not 1<=len(o['text'])<=1000 or not isinstance(o.get('tile'),str) or type(o.get('confidence')) not in (int,float) or not 0<=o['confidence']<=1 or not box_valid(o.get('box')): raise ValueError(f'Invalid observation {i}')
    return obs

def joins(observations):
    """Only adjacent fragments from the same tile and nearly the same baseline."""
    ordered=sorted((o for o in observations if o['confidence']>=.5 and ' '.join(tokens(o['text'])) not in GENERIC),key=lambda o:(o['tile'],o['box'][1],o['box'][0]))
    out=[]
    for a in ordered:
        l,t,r,b=a['box']; h=b-t; hits=[]
        for z in ordered:
            if a is z or a['tile']!=z['tile']:continue
            L,T,R,B=z['box']; H=B-T
            if 0<=L-r<=min(.02,.8*min(h,H)) and min(b,B)-max(t,T)>=.75*min(h,H) and .65<=h/H<=1.55: hits.append(z)
        if len(hits)!=1:continue
        z=hits[0]; L,T,R,B=z['box']
        out.append(dict(id=a['id']+'+'+z['id'],tile=a['tile'],text=a['text']+' '+z['text'],confidence=min(a['confidence'],z['confidence']),box=[l,min(t,T),R,max(b,B)],components=[a['id'],z['id']]))
    return out

def combine(cat, observations, join_fragments=False):
    found={}; blocked={}; raw=[]
    for o in list(observations)+(joins(observations) if join_fragments else []):
        raw.append(dict(o))
        if o['confidence']<.5: continue
        for bucket,rows in cat.rank(o['text']).items():
            target=found if bucket=='candidates' else blocked
            for a in rows:
                k=key(a['name']); obj=target.setdefault(k,{'name':a['name'],'score':0.0,'evidence':[],'sources':a['sources'],'scope_evidence':a['scope_evidence']})
                obj['score']=max(obj['score'],a['score'])
                obj['evidence'].append({'observation_id':o['id'],'tile':o['tile'],'text':o['text'],'ocr_confidence':o['confidence'],'span':a['span'],'score':a['score'],'components':o.get('components',[])})
    # Duplicated crops are correlated: never multiply score by number of OCR reads.
    candidates=sorted(found.values(),key=lambda x:(-x['score'],x['name']))[:8]
    excluded=sorted(blocked.values(),key=lambda x:(-x['score'],x['name']))[:3]
    score=candidates[0]['score'] if candidates else 0
    status='no_candidate'
    if excluded and excluded[0]['score']>=score-.025: status='scope_review'
    elif candidates:
        if score<.86: status='weak_evidence'
        elif len(candidates)>1 and score-candidates[1]['score']<.07: status='ambiguous'
        else: status='manual_review'
    return dict(status=status,candidates=candidates,excluded_scope=excluded,observations=raw,confirmed=False,**FLAGS)

def manual_regions(scan, regions):
    if not isinstance(regions,dict) or regions.get('source_sha256')!=scan['source_sha256']: raise ValueError('Regions belong to another photo')
    rows=regions.get('regions')
    if not isinstance(rows,list) or not 1<=len(rows)<=500: raise ValueError('Invalid regions')
    ids=set()
    for r in rows:
        if not isinstance(r.get('id'),str) or not r['id'] or r['id'] in ids or not box_valid(r.get('box')): raise ValueError('Invalid region')
        ids.add(r['id'])
    grouped={r['id']:[] for r in rows}; unassigned=[]
    for i,o in enumerate(validate_observations(scan)):
        o=dict(o,id=f'O{i+1:05d}'); b=o['box']; x,y=(b[0]+b[2])/2,(b[1]+b[3])/2
        hits=[r['id'] for r in rows if r['box'][0]<=x<=r['box'][2] and r['box'][1]<=y<=r['box'][3]]
        if len(hits)==1: grouped[hits[0]].append(o)
        else: unassigned.append(dict(o,reason='overlap' if hits else 'outside'))
    return [(r['id'],r['box'],grouped[r['id']]) for r in rows],unassigned

def report(cat,scan,groups,unassigned,mode):
    return {'schema':'jarvis-candidate-audit-v1','source_sha256':scan['source_sha256'],'width':scan['width'],'height':scan['height'],'mode':mode,'native_ocr_executed':False,'catalog_keys':cat.eligible_count,'rows':[dict(id=i,box=b,**combine(cat,o,join_fragments=mode=='manual_regions')) for i,b,o in groups],'unassigned':unassigned,**FLAGS}
