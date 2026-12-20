"""Conservative suggestions: never infer a missing model number or suffix."""
from functools import lru_cache
from preview_v15.name_match import suggest as legacy, tokens, ratio

def equivalent(a,b):
    if a==b:return True
    # Explicit model-year shorthand only when both values are present.
    if a.isdigit() and b.isdigit() and {len(a),len(b)}=={2,4}:
        long,short=sorted((a,b),key=len,reverse=True)
        return long[:2] in ('19','20') and long[-2:]==short
    # OCR O/0 and I/1 in mixed alphanumeric codes, not arbitrary changed digits.
    if any(c.isdigit() for c in a) and not a.isdigit():
        norm=lambda x:x.translate(str.maketrans({'o':'0','i':'1','l':'1'}))
        return norm(a)==norm(b)
    if any(c.isdigit() for c in a+b) or min(len(a),len(b))<4:return False
    return ratio(a,b)>=(.75 if len(a)==len(b)==4 else .8)

def evidence(name,span):
    n=tokens(name);t=tokens(span)
    # Account for adjacent token splits such as GT 40 / GT40 and 2.7 / 27.
    @lru_cache(None)
    def walk(i,j):
        if i==len(n):return j==len(t)
        if j==len(t):return False
        for ni,tj in ((1,1),(1,2),(2,1)):
            if i+ni>len(n) or j+tj>len(t):continue
            a=''.join(n[i:i+ni]);b=''.join(t[j:j+tj])
            if ni==tj==1:
                ok=equivalent(a,b)
            else:
                ok=a==b
            if ok and walk(i+ni,j+tj):return True
        return False
    return walk(0,0)

class Matcher:
    def __init__(self):self.cache={}
    def __call__(self,text,names):
        key=(text,tuple(names))
        if key in self.cache:return self.cache[key]
        old=legacy(text,names)
        result=dict(old)
        if old['name']:
            top=old['alternatives'][0]
            if not evidence(top['name'],top['ocr_span']):
                result.update(name='',status='insufficient_identity_evidence',confirmed=False)
        if len(self.cache)<2000:self.cache[key]=result
        return result
