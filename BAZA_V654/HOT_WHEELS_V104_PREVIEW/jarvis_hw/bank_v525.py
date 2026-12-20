"""One-entry, scan-local cache for immutable reference inputs."""
from contextvars import ContextVar
from contextlib import contextmanager
from .reuse_v565 import copy_bank
from hashlib import sha256

_active = ContextVar('hw_bank_v525', default=None)

@contextmanager
def scope():
    state={'key':None,'bank':None,'builds':0,'reuses':0}
    token=_active.set(state)
    try:
        yield state
    finally:
        _active.reset(token)
        state['key']=state['bank']=None

def key_for(records):
    keys=[]
    for r in records:
        raw=r['image']
        if type(raw) is not bytes or sha256(raw).hexdigest()!=r['sha256']:
            raise ValueError('Reference digest mismatch')
        fields=(r['sha256'],r['variant'],r['source'],r.get('parent_sha256'))
        if any(type(x) is not str and x is not None for x in fields):
            raise ValueError('Invalid reference metadata')
        keys.append(fields+(r.get('reviewed') is True,))
    return tuple(keys)

def prepare(builder, records):
    state=_active.get()
    if state is None:
        return builder(records)
    rows=list(records)
    key=key_for(rows)
    if state['key']==key:
        state['reuses']+=1
        return copy_bank(state['bank'])
    bank=builder(rows)
    state['builds']+=1
    state['key'],state['bank']=key,copy_bank(bank)
    return bank
