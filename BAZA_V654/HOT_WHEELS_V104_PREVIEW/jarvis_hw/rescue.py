"""V44: bounded fuzzy OCR rescue. Alternative suggestions only, never automatic approval."""
from collections import defaultdict, Counter
from functools import lru_cache
from .rank import key,tokens,grams,ratio,GENERIC,numeric_adjust,year
from .evidence import combine, FLAGS

# Confusable character classes used only for fuzzy retrieval, never identity or exact matching.
TABLE=str.maketrans({'0':'o','1':'i','l':'i','5':'s','8':'b','2':'z','3':'e','4':'a','6':'g','7':'t','9':'g'})
def fold(s):return s.translate(TABLE)

class Rescue:
    def __init__(self,cat):
        self.cat=cat;self.index=defaultdict(set)
        for k,item in cat.names.items():
            for g in grams(fold(item['match_key'])):self.index[g].add(k)
    @lru_cache(maxsize=2048)
    def find(self,text):
        t=tokens(text)
        if len(t)<2 or ' '.join(t) in GENERIC or len(key(text))<7 or len(t)>32:return ()
        found={}
        # Also try a prefix before bilingual labels, bounded trim only.
        windows=[t]
        if '/' in text:windows.append(tokens(text.split('/',1)[0]))
        for w in windows:
            if len(w)<2:continue
            s=''.join(w); f=fold(s); gs=grams(f); counts=Counter(k for g in gs for k in self.index.get(g,()))
            for k,c in sorted(counts.items(),key=lambda x:(-x[1],x[0]))[:120]:
                item=self.cat.names[k]; nt=item['tokens']; mk=item['match_key']; fm=fold(mk)
                if abs(len(s)-len(mk))>max(5,int(len(mk)*.4)):continue
                if c<max(1,min(len(gs),len(grams(fm)))*.18):continue
                raw=ratio(s,mk); folded=ratio(f,fm)
                sim=.55*raw+.45*folded
                anchor=max((ratio(fold(a),fold(b)) for a in w for b in nt if len(a)>=3 and len(b)>=3),default=0)
                core_sim=ratio(fold(''.join(w[1:])),fold(''.join(nt[1:]))) if year(w) and year(nt) else 0
                if (sim<.67 or anchor<.63) and core_sim<.87:continue
                # Explicit conflicts remain a penalty; partial digit OCR is not identity.
                penalty=numeric_adjust(nt,w)*.55
                # Prefer matching token count and complete label, not a short substring.
                score=sim-penalty-.035*abs(len(w)-len(nt))
                if core_sim>=.87:score=max(score,.65+.12*(core_sim-.87))
                if score<.62:continue
                obj=dict(name=item['name'],score=round(min(.845,score),6),sources=[x['source'] for x in item['eligible']],scope_evidence=[] if item['eligible'] else item['excluded'],scope='eligible' if item['eligible'] else 'excluded',span=' '.join(w),method='ocr_rescue',raw_similarity=round(raw,6),folded_similarity=round(folded,6))
                if k not in found or obj['score']>found[k]['score']:found[k]=obj
        return tuple(sorted(found.values(),key=lambda a:(-a['score'],a['name']))[:10])
    def corroborated(self,observations):
        """Weak full read plus a second, spatially grouped read supporting its suffix.
        Correlated crops are not independent; this never boosts above weak evidence.
        """
        obs=[o for o in observations if o['confidence']>=.5 and len(tokens(o['text']))>=2]
        if len({o['tile'] for o in obs})<2:return []
        out=[]
        for a in obs:
            w=tokens(a['text']);s=''.join(w); f=fold(s); gs=grams(f)
            if len(s)<12:continue
            counts=Counter(k for g in gs for k in self.index.get(g,()))
            for k,c in sorted(counts.items(),key=lambda x:(-x[1],x[0]))[:80]:
                it=self.cat.names[k];nt=it['tokens'];mk=it['match_key'];fm=fold(mk)
                if abs(len(s)-len(mk))>max(5,int(len(mk)*.35)) or len(nt)<3 or c<3:continue
                sim=.55*ratio(s,mk)+.45*ratio(f,fm)
                anchor=max((ratio(fold(x),fold(y)) for x in w for y in nt if len(x)>=4 and len(y)>=4),default=0)
                if sim<.63 or anchor<.80:continue
                support=[]
                for b in obs:
                    if a['tile']==b['tile'] or key(a['text'])==key(b['text']):continue
                    bt=tokens(b['text']);bs=fold(''.join(bt));suffix=fold(''.join(nt[-len(bt):]))
                    # At least two tokens and a distinctive, nontrivial suffix or full read.
                    if len(bs)>=7 and (ratio(bs,suffix)>=.78 or (len(bs)>=.8*len(fm) and ratio(bs,fm)>=.64)):
                        support.append(b)
                if not support:continue
                score=round(min(.79,.66+.35*(sim-.63)),6)
                out.append((it,score,a,support))
        return out
    def combine(self,observations):
        base=combine(self.cat,observations,join_fragments=True)
        # Strong or scope-sensitive baseline results are not demoted by rescue.
        if base['status'] in ('manual_review','scope_review'):return base
        buckets={k:{key(a['name']):a for a in base[k]} for k in ('candidates','excluded_scope')}
        for o in base['observations']:
            if o['confidence']<.5:continue
            for a in self.find(o['text']):
                bucket='candidates' if a['scope']=='eligible' else 'excluded_scope'; k=key(a['name']); obj=buckets[bucket].setdefault(k,dict(name=a['name'],score=0.,sources=a['sources'],scope_evidence=a['scope_evidence'],evidence=[]))
                obj['score']=max(obj['score'],a['score']);obj['evidence'].append(dict(observation_id=o['id'],tile=o['tile'],text=o['text'],ocr_confidence=o['confidence'],span=a['span'],score=a['score'],components=o.get('components',[]),method='ocr_rescue',raw_similarity=a['raw_similarity'],folded_similarity=a['folded_similarity']))
        for it,score,a,support in self.corroborated(base['observations']):
            k=key(it['name']);bucket='candidates' if it['eligible'] else 'excluded_scope';obj=buckets[bucket].setdefault(k,dict(name=it['name'],score=0.,sources=[x['source'] for x in it['eligible']],scope_evidence=[] if it['eligible'] else it['excluded'],evidence=[]))
            obj['score']=max(obj['score'],score)
            obj['evidence'].append(dict(observation_id=a['id'],tile=a['tile'],text=a['text'],ocr_confidence=a['confidence'],span=a['text'],score=score,components=[o['id'] for o in support],method='corroborated_ocr_rescue'))
        for k,b in buckets.items():base[k]=sorted(b.values(),key=lambda a:(-a['score'],a['name']))[:8 if k=='candidates' else 3]
        cs,ex=base['candidates'],base['excluded_scope']; score=cs[0]['score'] if cs else 0
        if ex and ex[0]['score']>=score-.025:base['status']='scope_review'
        elif cs:base['status']='weak_evidence' if score<.86 else 'ambiguous'
        return base
