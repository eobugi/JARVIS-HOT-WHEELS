"""Bound aggregate reference work before decoding images."""
def bounded(refs, limit=80_000_000):
    out=[]; total=0
    for r in refs:
        if len(out)>=64 or not isinstance(r,dict): raise ValueError('Reference count/type')
        raw=r.get('image')
        if not isinstance(raw,bytes) or not raw or len(raw)>20_000_000: raise ValueError('Reference bytes')
        total+=len(raw)
        if total>limit: raise ValueError('Aggregate reference byte limit')
        out.append(r)
    return out
