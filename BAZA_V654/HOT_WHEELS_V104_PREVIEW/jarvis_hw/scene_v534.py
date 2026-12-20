"""Opt-in exact-crop feature reuse; preserves all V529 action gates."""
from .query_v530 import scope,diagnostics
from .scene_v529 import scan as baseline
from .state_v508 import seal

def scan(raw,refs):
    with scope() as state:
        result=baseline(raw,refs)
        return seal(dict(result,query_diagnostics=diagnostics(state)))
