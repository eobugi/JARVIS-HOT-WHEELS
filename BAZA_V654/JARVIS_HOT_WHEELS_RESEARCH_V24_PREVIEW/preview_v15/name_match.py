"""Read-only name suggestions, with explicit development vocabulary and abstention."""
import re, unicodedata
from difflib import SequenceMatcher

def tokens(s):
    s=unicodedata.normalize('NFKD',s.casefold()).encode('ascii','ignore').decode()
    return re.findall(r'[a-z0-9]+',s)

def compact(s): return ''.join(tokens(s))
def ratio(a,b): return SequenceMatcher(None,a,b,autojunk=False).ratio()

def suggest(text,names):
    if not isinstance(text,str) or len(text)>8000: raise ValueError('OCR text limit')
    if len(names)>10000: raise ValueError('Vocabulary limit')
    t=tokens(text)
    if not t: return {'name':'','status':'no_text','alternatives':[],'confirmed':False}
    candidates=[]
    for name in sorted(set(names)):
        nt=tokens(name); key=''.join(nt)
        if len(key)<6: continue
        best=(0.0,'')
        for start in range(len(t)):
            for size in range(max(1,len(nt)-2),len(nt)+3):
                if start+size>len(t):continue
                w=t[start:start+size]; joined=''.join(w)
                if abs(len(joined)-len(key))>max(3,len(key)//4): continue
                score=ratio(key,joined)
                # Short names require exact match; fuzzy suggestions require a substantial word anchor.
                anchor=any(len(a)>=4 and any(ratio(a,b)>=.8 for b in w) for a in nt if a.isalpha())
                if score<1 and (len(key)<10 or not anchor):continue
                # Avoid matching a short model to a longer attached numeral, e.g. GT vs GT40.
                if score==1 and size==len(nt) and w!=nt and ''.join(w)!=key:continue
                if score>best[0]: best=(score,' '.join(w))
        if best[0]>=.83: candidates.append((best[0],name,best[1]))
    candidates.sort(key=lambda x:(-x[0],-len(compact(x[1])),x[1]))
    # Longer exact name takes precedence over a name entirely contained in it, if same OCR evidence.
    candidates=[x for x in candidates if not any(y[0]==1 and x[0]==1 and x[2]!=y[2] and (' '+x[2]+' ') in (' '+y[2]+' ') and len(y[2])>len(x[2]) for y in candidates)]
    alternatives=[{'name':n,'similarity':round(s,3),'ocr_span':span} for s,n,span in candidates[:3]]
    if not candidates:return {'name':'','status':'no_match','alternatives':[],'confirmed':False}
    top=candidates[0]
    if len(candidates)>1 and top[0]-candidates[1][0]<.07:return {'name':'','status':'ambiguous','alternatives':alternatives,'confirmed':False}
    return {'name':top[1],'status':'review_exact' if top[0]==1 else 'review_fuzzy','alternatives':alternatives,'confirmed':False}
