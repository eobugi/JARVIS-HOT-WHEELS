"""Bounded scan-local reuse of exact query pixels; never cache identities."""
from collections import OrderedDict
from contextlib import contextmanager
from contextvars import ContextVar
from copy import deepcopy
from hashlib import sha256

_active = ContextVar('hw_query_v530', default=None)

@contextmanager
def scope(limit=16):
    if type(limit) is not int or not 1 <= limit <= 64:
        raise ValueError('Invalid cache capacity')
    state=dict(cache=OrderedDict(),limit=limit,builds=0,hits=0,bypasses=0,evictions=0)
    token=_active.set(state)
    try:
        yield state
    finally:
        state['cache'].clear()
        _active.reset(token)

def prepare(im, builder):
    state=_active.get()
    if state is None:
        return builder(im)
    # Only ordinary RGB/L crops; bound the cost of hashing and copying.
    if im.mode not in ('RGB','L') or im.width*im.height > 1000000:
        state['bypasses']+=1
        return builder(im)
    key=(im.mode,im.size,sha256(im.tobytes()).digest())
    cache=state['cache']
    if key in cache:
        state['hits']+=1
        cache.move_to_end(key)
        return deepcopy(cache[key])
    result=builder(im)
    cache[key]=deepcopy(result)
    state['builds']+=1
    if len(cache)>state['limit']:
        cache.popitem(last=False)
        state['evictions']+=1
    return result

def diagnostics(state):
    return {k:state[k] for k in ('builds','hits','bypasses','evictions')} | {'requests':state['builds']+state['hits']+state['bypasses'],'speedup_verified':False}
