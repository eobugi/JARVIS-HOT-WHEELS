"""Opt-in native alignment preview, retaining all prior action gates."""
from .align_v535 import scope
from .scene_v534 import scan as baseline
from .state_v508 import seal

def scan(raw,refs):
    with scope('pillow') as state:
        result=baseline(raw,refs)
        return seal(dict(result,alignment_diagnostics=dict(state,speedup_verified=False)))
