"""Opt-in observed-reuse policy, preserving V564 recognition and action gates."""
from .scene_v564 import planned_scope, baseline
from .reuse_v565 import scope
from .state_v508 import seal
from time import perf_counter

def scan(raw,refs,*,expected_reuse=None,budget_bytes=32*1024*1024,minimum_reuse=3,promotion_after=None):
    # Unknown workload: wait for actual repeated uses, not a guessed photo count.
    threshold=minimum_reuse if promotion_after is None else promotion_after
    with planned_scope(expected_reuse,budget_bytes,minimum_reuse,threshold) as state:
        state['shared_bank_copies']=0
        start=perf_counter()
        with scope(state): result=baseline(raw,refs)
        state['elapsed_seconds']=perf_counter()-start
        state['observed_fits']=state['pillow_fits']+state['vector_fits']
        state['reuse_policy']='observed' if expected_reuse is None else 'declared'
        return seal(dict(result,alignment_diagnostics=dict(state,speedup_verified=False)))
