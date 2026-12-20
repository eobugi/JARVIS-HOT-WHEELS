"""Rank full-line evidence. Similarity scores are not probabilities of identity."""
from collections import defaultdict
from rapidfuzz import fuzz,process
from .card_catalog_v698 import normalize


def rank(reads,index):
    groups=defaultdict(dict)
    for read in reads:
        q=normalize(read['text'])
        if len(q.replace(' ',''))<8: continue
        for key,score,_ in process.extract(q,index.keys(),scorer=fuzz.ratio,score_cutoff=65,limit=8):
            if len(key.replace(' ',''))<8: continue
            # Do not let repeated identical OCR strings masquerade as independent votes.
            k=(read['band'],key)
            groups[k][q]=max(score,groups[k].get(q,0))
    by_name={}
    for (band,key),evidence in groups.items():
        row=dict(normalized_name=key,band=band,score=round(max(evidence.values()),2),
                 supporting_reads=sum(s>=80 for s in evidence.values()),
                 evidence=sorted(evidence),sources=index[key])
        order=lambda x:(x['score'],x['supporting_reads'])
        if key not in by_name or order(row)>order(by_name[key]): by_name[key]=row
    ranked=sorted(by_name.values(),key=lambda x:(-x['score'],-x['supporting_reads'],x['normalized_name']))
    return ranked[:5]


def decide(baseline,reads,index):
    ranked=rank(reads,index)
    exact=[c for c in baseline.get('catalog_candidates',[]) if c['exact_text']]
    result=dict(review_candidates=ranked,suggested_name=None,status='unresolved',confirmed=False,valuation_allowed=False)
    if len(exact)==1:
        if ranked and ranked[0]['score']==100 and ranked[0]['normalized_name']!=exact[0]['normalized_name']:
            result['status']='conflicting_text'; return result
        result.update(suggested_name=exact[0]['normalized_name'],status='exact_text_review')
    elif len(exact)>1: result['status']='conflicting_text'
    elif ranked:
        top=ranked[0]; margin=top['score']-(ranked[1]['score'] if len(ranked)>1 else 0)
        if top['score']==100 and (len(ranked)==1 or ranked[1]['score']<100):
            result.update(suggested_name=top['normalized_name'],status='exact_text_review')
        elif top['score']>=88 and margin>=8 and top['supporting_reads']>=2:
            result.update(suggested_name=top['normalized_name'],status='fuzzy_text_review')
    return result
