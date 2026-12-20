"""Opt-in reuse hint; no changes to recognition scoring or action gates."""
from .align_v535 import scope
from .scene_v534 import scan as baseline
from .state_v508 import seal
from contextlib import contextmanager

@contextmanager
def planned_scope(expected_reuse=None, budget_bytes=32*1024*1024, minimum_reuse=3, promotion_after=2):
    for n in (expected_reuse,):
        if n is not None and (type(n) is not int or n<1):
            raise ValueError('Invalid reuse hint')
    if type(minimum_reuse) is not int or minimum_reuse<2: raise ValueError('Invalid minimum reuse')
    if type(budget_bytes) is not int or budget_bytes<0: raise ValueError('Invalid budget')
    with scope('adaptive',budget_bytes,promotion_after) as state:
        state.update(expected_reuse=expected_reuse,minimum_reuse=minimum_reuse,planned_skips=0)
        yield state

def scan(raw,refs,**options):
    with planned_scope(**options) as state:
        result=baseline(raw,refs)
        return seal(dict(result,alignment_diagnostics=dict(state,speedup_verified=False)))
