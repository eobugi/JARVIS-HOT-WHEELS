"""Opt-in byte alignment with exact scoring and scan-local counters."""
from contextlib import contextmanager
from contextvars import ContextVar
from PIL import ImageChops
from . import vector_v545 as vector
from . import adaptive_v550 as adaptive
from .fast_v471 import shifts as old_shifts, fit as old_fit

_active = ContextVar('hw_align_v535', default=None)

@contextmanager
def scope(backend="bytes", budget_bytes=32*1024*1024, promotion_after=2):
    if backend not in ("bytes", "pillow", "auto", "adaptive"): raise ValueError("Unknown backend")
    state=dict(prepared=0,comparisons=0,pruned=0,fallbacks=0,backend=backend)
    if backend == 'auto': state.update(vector_available=vector.np is not None, vector_fits=0)
    if backend == "adaptive":
        if not isinstance(budget_bytes,int) or budget_bytes < 0: raise ValueError("Invalid budget")
        if type(promotion_after) is not int or promotion_after < 2: raise ValueError('Invalid promotion threshold')
        state.update(promotion_after=promotion_after, runtime_fallbacks=0, budget_bytes=budget_bytes,reserved_bytes=0,promotions=0,promotion_denied=0,pillow_fits=0,vector_fits=0)
    token=_active.set(state)
    try:
        yield state
    finally:
        _active.reset(token)

def shifts(ref):
    rows=old_shifts(ref)
    state=_active.get()
    if state is None or ref.mode!='L' or ref.size!=(32,12):
        return rows
    state['prepared']+=len(rows)
    if state['backend']=='auto': return vector.prepare(rows)
    if state['backend']=='adaptive': return adaptive.LazyBank(tuple(rows),state)
    return rows if state['backend']=='pillow' else [(im.tobytes(),f,x,y) for im,f,x,y in rows]

def fit(q,variants):
    state=_active.get()
    if isinstance(variants,adaptive.LazyBank):
        return adaptive.fit(q,variants,state)
    if isinstance(variants,vector.Bank):
        if vector.np is not None and q.mode=='L' and q.size==(32,12):
            if state is not None:
                state['comparisons']+=len(variants.metadata)
                state['vector_fits']=state.get('vector_fits',0)+1
            return vector.fit(q,variants)
        variants=variants.original
    if state is not None and state['backend']=='pillow' and variants and q.mode=='L' and q.size==(32,12) and all(getattr(v[0],'mode',None)=='L' and v[0].size==(26,8) for v in variants):
        return pillow_fit(q,variants,state)
    if not variants or not isinstance(variants[0][0],bytes):
        if state is not None: state['fallbacks']+=1
        return old_fit(q,variants)
    if q.mode!='L' or q.size!=(32,12):
        raise ValueError('Byte alignment requires a 32 by 12 grayscale template')
    patch=q.crop((3,2,29,10)).tobytes()
    best=None
    for other,f,x,y in variants:
        if len(other)!=208: raise ValueError('Invalid reference patch')
        penalty=1.6*(abs(x)+abs(y))+f
        # All pixel distances are nonnegative. Strict comparison preserves tie order.
        if best is not None and penalty>best[0]:
            if state is not None: state['pruned']+=1
            continue
        cost=sum(abs(a-b) for a,b in zip(patch,other))/208+1.6*(abs(x)+abs(y))+f
        candidate=(cost,f,x,y)
        if state is not None: state['comparisons']+=1
        if best is None or candidate<best: best=candidate
    cost,f,x,y=best
    return dict(score=max(0,1-cost/100),mirror=bool(f),dx=x,dy=y)


def pillow_fit(q,variants,state):
    """Use native pixel differences and the same strict pruning bound."""
    patch=q.crop((3,2,29,10))
    best=None
    for other,f,x,y in variants:
        penalty=1.6*(abs(x)+abs(y))+f
        if best is not None and penalty>best[0]:
            state['pruned']+=1
            continue
        cost=sum(ImageChops.difference(patch,other).tobytes())/208+1.6*(abs(x)+abs(y))+f
        candidate=(cost,f,x,y)
        state['comparisons']+=1
        if best is None or candidate<best: best=candidate
    cost,f,x,y=best
    return dict(score=max(0,1-cost/100),mirror=bool(f),dx=x,dy=y)
