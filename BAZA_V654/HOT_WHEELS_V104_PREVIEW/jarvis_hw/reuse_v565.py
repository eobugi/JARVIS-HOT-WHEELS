"""Opt-in sharing of lazy alignment banks within one scan only."""
from contextvars import ContextVar
from contextlib import contextmanager
from copy import deepcopy
from .adaptive_v550 import LazyBank
_active=ContextVar('hw_reuse_v565',default=None)
@contextmanager
def scope(owner):
    token=_active.set(owner)
    try: yield
    finally: _active.reset(token)

def copy_bank(bank):
    owner=_active.get()
    if owner is None: return deepcopy(bank)
    # Only the alignment bank is shared; mutable candidate metadata is copied.
    memo={id(row[1]):row[1] for row in bank if isinstance(row,(tuple,list)) and len(row)>1 and isinstance(row[1],LazyBank) and row[1].owner is owner}
    owner['shared_bank_copies']=owner.get('shared_bank_copies',0)+len(memo)
    return deepcopy(bank,memo)
