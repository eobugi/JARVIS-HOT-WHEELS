"""Opt-in vector preview; no changes to action gates."""
from .align_v535 import scope
from .scene_v534 import scan as baseline
from .state_v508 import seal

def scan(raw,refs):
    with scope('auto') as state:
        result=baseline(raw,refs)
        return seal(dict(result,alignment_diagnostics=dict(state,speedup_verified=False)))
