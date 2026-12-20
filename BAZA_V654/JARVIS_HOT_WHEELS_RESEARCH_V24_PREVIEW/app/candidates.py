"""EBAY21: local suggestions from explicitly observed identifiers, never automatic confirmation."""
import unicodedata
from .search import ebay_url
KEYS=('casting','manufacturer','series','year','product_code','variant','color')
def norm(s):
    return ' '.join(unicodedata.normalize('NFKC',s).casefold().split())
def suggest(catalog,sku,observations):
    catalog.get(sku)
    if not isinstance(observations,dict) or not set(observations)<=set(KEYS): raise ValueError('Nieprawidłowe obserwacje')
    if any(not isinstance(v,str) or len(v)>2000 for v in observations.values()): raise ValueError('Nieprawidłowa obserwacja')
    obs={k:norm(v) for k,v in observations.items() if norm(v)}
    if not any(k in obs for k in ('casting','product_code')): raise ValueError('Podaj odczytany casting lub numer produktu')
    groups={}
    for c in catalog.all():
        if c.sku==sku or c.confidence!='confirmed':continue
        if not all(norm(getattr(c,k))==v for k,v in obs.items()):continue
        identity=tuple(getattr(c,k) for k in KEYS)
        group=groups.setdefault(identity,{'reference_sku':c.sku,'identity':dict(zip(KEYS,identity)),'references':0})
        group['references']+=1
    q=' '.join(['Hot Wheels']+[observations[k].strip() for k in ('casting','product_code','series','year','variant','color') if k in obs])
    return {'candidates':list(groups.values())[:50],'distinct_count':len(groups),'observed_fields':list(obs),'unobserved_fields':[k for k in KEYS if k not in obs],'active_url':ebay_url(q),'sold_url':ebay_url(q,sold=True),'confirmed':False}
