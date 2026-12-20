"""Experimental full-label matching, only for previously empty text regions."""
from copy import deepcopy
from functools import lru_cache
from .rank import key, tokens, ratio, GENERIC, digits
from .rescue import fold
from .evidence import FLAGS, box_valid


def similarity(a,b):
    return .65*ratio(a,b)+.35*ratio(fold(a),fold(b))

class Distorted:
    def __init__(self, catalog):
        self.catalog=catalog
        self.entries=[(k,i,tuple(i['tokens'])) for k,i in catalog.names.items() if len(i['tokens'])>=2]

    @lru_cache(maxsize=2048)
    def find(self,text):
        t=tokens(text)
        if not 2<=len(t)<=9 or len(''.join(t))<9 or ' '.join(t) in GENERIC:return ()
        scored=[]
        for k,it,nt in self.entries:
            if len(t)!=len(nt):continue
            # Explicit conflicting digit strings are not repaired by fuzzy matching.
            if any(digits(a) and digits(b) and digits(a)!=digits(b) for a,b in zip(t,nt)):continue
            if abs(len(''.join(t))-len(''.join(nt)))>3:continue
            pairs=[similarity(a,b) for a,b in zip(t,nt)]
            anchors=[p for a,b,p in zip(t,nt,pairs) if min(len(a),len(b))>=3 and any(c.isalpha() for c in a+b)]
            if len(anchors)<2 or max(anchors)<.80 or min(pairs)<.48:continue
            full=similarity(''.join(t),''.join(nt));mean=sum(pairs)/len(pairs)
            if full<.70 or mean<.68:continue
            score=.65*full+.35*mean
            if score<.73:continue
            scored.append((score,k,it,full,mean))
        scored.sort(key=lambda x:(-x[0],x[1]))
        # Do not decide close competitors, including out-of-scope catalog entries.
        if not scored or (len(scored)>1 and scored[0][0]-scored[1][0]<.055):return ()
        score,k,it,full,mean=scored[0]
        return ((k,min(.79,score),full,mean),)

    def apply(self,report):
        if report.get('schema')!='jarvis-candidate-audit-v1' or any(report.get(k) is not False for k in FLAGS):raise ValueError('Unsafe report')
        out=deepcopy(report);audit=[]
        for row in out['rows']:
            if row.get('status')!='no_candidate' or row['candidates'] or row['excluded_scope'] or row.get('confirmed') is not False:continue
            found={}
            for o in row['observations']:
                if o['confidence']<.5 or o.get('components') or not box_valid(o['box']):continue
                for k,s,f,m in self.find(o['text']):
                    it=self.catalog.names[k]; a=found.setdefault(k,dict(name=it['name'],score=0.,sources=[x['source'] for x in it['eligible']],scope_evidence=[] if it['eligible'] else it['excluded'],evidence=[]))
                    a['score']=max(a['score'],round(s,6));a['evidence'].append(dict(observation_id=o['id'],tile=o['tile'],text=o['text'],ocr_confidence=o['confidence'],span=o['text'],score=round(s,6),components=[],method='distorted_v105',full_similarity=round(f,6),token_similarity=round(m,6)))
            if len(found)!=1:continue # conflict between reads: abstain
            k,a=next(iter(found.items()));bucket='candidates' if self.catalog.names[k]['eligible'] else 'excluded_scope';row[bucket]=[a];row['status']='weak_evidence' if bucket=='candidates' else 'scope_review';audit.append(dict(region=row['id'],name=a['name'],bucket=bucket))
        out['distorted_audit']=audit;out['automatic_promotion']=False
        return out
