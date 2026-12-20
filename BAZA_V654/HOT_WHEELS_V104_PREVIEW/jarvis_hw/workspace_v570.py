"""Opt-in bounded vector workspace; no global or cross-scan cache."""
from contextlib import contextmanager
from contextvars import ContextVar
_active=ContextVar('hw_workspace_v570',default=None)
@contextmanager
def scope():
    state=dict(vector_calls=0,workspace_peak_bytes=0,workspace_total_bytes=0)
    token=_active.set(state)
    try: yield state
    finally: _active.reset(token)

def active(): return _active.get()

def sums(np,pixels,query,state):
    # Signed int16 differences are safe for uint8 inputs. Reuse the difference array.
    work=np.empty_like(pixels)
    np.subtract(pixels,query,out=work)
    np.abs(work,out=work)
    result=work.sum(axis=1)
    size=work.nbytes+query.nbytes+result.nbytes
    state['vector_calls']+=1
    state['workspace_peak_bytes']=max(state['workspace_peak_bytes'],size)
    state['workspace_total_bytes']+=size
    return result
