"""V27: conservative, auditable lexical candidates from V26 scope CSV; no identification."""
import csv, io, re, unicodedata, zipfile
from collections import defaultdict
from difflib import SequenceMatcher
from functools import lru_cache

CONFUSABLE = str.maketrans('АВЕКМНОРСТУХІаекморстухі', 'ABEKMHOPCTYXIaekmopctyxi')
GENERIC = {'batman','hot wheels','mattel','euro','exoticars','compact kings','hw starting grid','muscle mania','then and now','retro racers','race day','track stars'}

def identity_tokens(s):
    s=unicodedata.normalize('NFKD',s.translate(CONFUSABLE)).lower()
    t=re.findall(r'[a-z0-9]+',s.encode('ascii','ignore').decode())
    return t

def tokens(s):
    t=identity_tokens(s)
    if len(t)>1 and re.fullmatch(r'(19|20)\d\d',t[0]): t[0]=t[0][-2:]
    return t

def key(s): return ''.join(identity_tokens(s))
def grams(s): return {s[i:i+3] for i in range(len(s)-2)}
def ratio(a,b): return SequenceMatcher(None,a,b,autojunk=False).ratio()
def digits(s): return re.findall(r'\d+',s)
def year(t): return t[0] if len(t)>1 and re.fullmatch(r'\d{2}',t[0]) else None

def numeric_adjust(a,b):
    # Model numbers are evidence, not freely interchangeable. OCR digit-like letters
    # may remain unresolved; they never create confirmed model/variant identities.
    da,db=digits(' '.join(a[bool(year(a)):])) ,digits(' '.join(b[bool(year(b)):]))
    penalty=0.0
    if year(a) and year(b) and year(a)!=year(b): penalty+=.20
    elif bool(year(a))!=bool(year(b)): penalty+=.055
    if da and db:
        if da!=db:
            shared=set(da)&set(db)
            penalty+=.025 if shared else .16
    elif da or db: penalty+=.11 if db else .065
    return penalty

class Catalog:
    def __init__(self, path):
        self.names={}; self.index=defaultdict(set)
        if zipfile.is_zipfile(path):
            with zipfile.ZipFile(path) as z: content=z.read('scope_index.csv').decode('utf-8-sig')
        else:
            with open(path,encoding='utf-8-sig') as f: content=f.read()
        for row in csv.DictReader(io.StringIO(content)):
            n=row['name']; k=key(n)
            if len(k)<6: continue
            item=self.names.setdefault(k,{'name':n,'eligible':[],'excluded':[],'tokens':tokens(n),'match_key':''.join(tokens(n))})
            bucket='eligible' if row['status']=='eligible' else 'excluded'
            entry={'name':n,'source':row['source'],'status':row['status'],'reason':row.get('reason','')}
            if entry not in item[bucket]: item[bucket].append(entry)
            if bucket=='eligible': item['name']=item['eligible'][0]['name']; item['tokens']=tokens(item['name'])
        for k in self.names:
            for g in grams(self.names[k]['match_key']): self.index[g].add(k)
        self.eligible_count=sum(bool(x['eligible']) for x in self.names.values())

    @lru_cache(maxsize=2048)
    def _rank(self,text):
        t=tokens(text)
        if not t or ' '.join(t) in GENERIC or len(key(text))<6 or len(t)>32: return (),()
        found={}
        # Full evidence first, then bounded trimming of surrounding OCR noise.
        for start in range(min(3,len(t))):
            for stop in range(max(start+1,len(t)-2),len(t)+1):
                w=t[start:stop]; s=''.join(w)
                if len(s)<6 or ' '.join(w) in GENERIC: continue
                gs=grams(s); counts=defaultdict(int)
                for g in gs:
                    for k in self.index.get(g,()): counts[k]+=1
                for k,c in counts.items():
                    item=self.names[k]; mk=item['match_key']; nt=item['tokens']
                    if abs(len(mk)-len(s))>max(3,len(mk)//3) or c<max(1,min(len(gs),len(grams(mk)))*.20): continue
                    sim=ratio(mk,s)
                    if sim<.76: continue
                    if len(w)==1 and (len(nt)>1 or sim<1 or len(s)<6): continue
                    if not any(len(a)>=3 and any(ratio(a,b)>=.74 for b in w) for a in nt): continue
                    coverage=len(s)/len(''.join(t))
                    score=sim-.26*(1-coverage)-numeric_adjust(nt,w)
                    # Do not reward dropping explicit numeric suffixes in surrounding text.
                    if any(ch.isdigit() for ch in ''.join(t[stop:])): score-=.08
                    # Preserve explicit centuries when both the catalog and OCR supply them.
                    original=identity_tokens(text); expected=identity_tokens(item['name'])
                    if start==0 and len(original)>1 and len(expected)>1 and re.fullmatch(r'(19|20)\d\d',original[0]) and re.fullmatch(r'(19|20)\d\d',expected[0]) and original[0]!=expected[0]: score-=.20
                    if score<.73: continue
                    obj={'name':item['name'],'score':round(score,6),'similarity':round(sim,6),'coverage':round(coverage,6),'span':' '.join(w),'sources':[x['source'] for x in item['eligible']],'scope': 'eligible' if item['eligible'] else 'excluded','scope_evidence':item['excluded'] if not item['eligible'] else []}
                    if k not in found or score>found[k]['score']: found[k]=obj
        ordered=sorted(found.values(),key=lambda x:(-x['score'],-x['coverage'],key(x['name'])!=key(text),x['name']))
        eligible=[x for x in ordered if x['scope']=='eligible'][:8]
        excluded=[x for x in ordered if x['scope']=='excluded'][:3]
        return tuple(eligible),tuple(excluded)

    def rank(self,text):
        from copy import deepcopy
        a,b=self._rank(text)
        return {'candidates':deepcopy(list(a)),'excluded_scope':deepcopy(list(b))}
