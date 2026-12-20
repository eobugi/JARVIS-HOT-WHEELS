"""Opt-in adaptive alignment with configurable promotion threshold."""
from .align_v535 import scope
from .scene_v534 import scan as baseline
from .state_v508 import seal

def scan(raw, refs, budget_bytes=32*1024*1024, promotion_after=2):
    with scope('adaptive', budget_bytes, promotion_after) as state:
        result=baseline(raw,refs)
        return seal(dict(result,alignment_diagnostics=dict(state,speedup_verified=False)))
