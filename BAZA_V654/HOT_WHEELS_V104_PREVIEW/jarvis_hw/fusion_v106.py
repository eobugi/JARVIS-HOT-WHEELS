"""Correlated OCR reads: pooled token support, with abstention and no approval."""
from copy import deepcopy
from collections import defaultdict
from .rank import tokens,key,digits,GENERIC
from .distorted_v105 import similarity
from .label_groups import same_line
from .evidence import FLAGS,box_valid

class Fusion:
    def __init__(self,cat):
        self.cat=cat;self.by_length=defaultdict(list)
        for k,it in cat.names.items():
            if 2<=len(it['tokens'])<=9:self.by_length[len(it['tokens'])].append((k,it))
    def reads(self,row):
        out=[];seen=set()
        for o in sorted(row['observations'],key=lambda x:(-x['confidence'],x['id'])):
            t=tokens(o['text']);k=tuple(t)
            if o['confidence']<.5 or o.get('components') or not box_valid(o['box']) or not 2<=len(t)<=9 or len(''.join(t))<9 or ' '.join(t) in GENERIC or k in seen:continue
            if not same_line(o,{'box':row['box']}):continue
            if not all(same_line(o,p) for p,_ in out):continue
            seen.add(k);out.append((o,t))
        return out
    def propose(self,reads):
        found={};groups=defaultdict(list)
        for o,t in reads:groups[len(t)].append((o,t))
        for n,g in groups.items():
            if len(g)<2 or len({o['tile'] for o,_ in g})<2:continue
            for k,it in self.by_length[n]:
                nt=it['tokens']; supporting=[]
                for o,t in g:
                    if abs(len(''.join(t))-len(''.join(nt)))>4:continue
                    if any(digits(a) and digits(b) and digits(a)!=digits(b) for a,b in zip(t,nt)):continue
                    s=[similarity(a,b) for a,b in zip(t,nt)]
                    if sum(s)/n>=.55 and min(s)>=.25:supporting.append((o,s))
                if len(supporting)<2 or len({o['tile'] for o,_ in supporting})<2:continue
                best=[max(s[j] for _,s in supporting) for j in range(n)]
                if min(best)<.48 or sum(best)/n<.72:continue
                if sum(x>=.75 and len(t)>=3 and any(c.isalpha() for c in t) for x,t in zip(best,nt))<2:continue
                # Each of two distinct readings must contribute an improvement to a different token.
                contributors={o['id'] for o,s in supporting if any(s[j]>max(v[j] for p,v in supporting if p['id']!=o['id'])+.025 for j in range(n))}
                if len(contributors)<2:continue
                score=sum(best)/n;found[k]=(score,supporting,best)
        ranked=sorted(found.items(),key=lambda x:(-x[1][0],x[0]))
        if not ranked or len(ranked)>1 and ranked[0][1][0]-ranked[1][1][0]<.07:return None
        return ranked[0]
    def apply(self,report):
        if report.get('schema')!='jarvis-candidate-audit-v1' or any(report.get(k) is not False for k in FLAGS):raise ValueError('Unsafe report')
        out=deepcopy(report);audit=[]
        for r in out['rows']:
            reads=self.reads(r);detail=dict(region=r['id'],distinct_texts=len(reads),independent_sources=1 if reads else 0,independence_verified=False,proposed=None)
            if r['status']=='no_candidate' and not r['candidates'] and not r['excluded_scope'] and r.get('confirmed') is False:
                p=self.propose(reads)
                if p:
                    k,(score,sup,best)=p;it=self.cat.names[k];b='candidates' if it['eligible'] else 'excluded_scope';score=round(min(.76,score),6)
                    r[b]=[dict(name=it['name'],score=score,sources=[x['source'] for x in it['eligible']],scope_evidence=[] if it['eligible'] else it['excluded'],evidence=[dict(observation_id=o['id'],tile=o['tile'],text=o['text'],ocr_confidence=o['confidence'],span=o['text'],score=score,components=[],method='correlated_fusion_v106',token_scores=[round(x,6) for x in s]) for o,s in sup])];r['status']='weak_evidence' if b=='candidates' else 'scope_review';detail.update(proposed=it['name'],bucket=b,pooled_token_scores=[round(x,6) for x in best])
            audit.append(detail)
        out['fusion_audit']=audit;out['automatic_promotion']=False
        return out
