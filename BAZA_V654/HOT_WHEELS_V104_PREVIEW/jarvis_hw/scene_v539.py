"""Opt-in exact alignment optimization; retains V534 action gates."""
from .align_v535 import scope
from .scene_v534 import scan as baseline
from .state_v508 import seal

def scan(raw,refs):
    with scope() as state:
        result=baseline(raw,refs)
        return seal(dict(result,alignment_diagnostics=dict(state,speedup_verified=False)))
