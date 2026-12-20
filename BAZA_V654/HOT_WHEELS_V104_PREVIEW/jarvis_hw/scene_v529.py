"""Opt-in V529 scan with isolated bank reuse and measured counters."""
from .bank_v525 import scope
from .scene_v524 import scan as baseline
from .state_v508 import seal
from .timing_v501 import measured

def scan(raw, refs):
    with scope() as state:
        report, elapsed=measured(baseline,raw,refs)
        builds,reuses=state['builds'],state['reuses']
        return seal(dict(report, bank_diagnostics=dict(builds=builds,reuses=reuses,
            requests=builds+reuses,elapsed_seconds=elapsed,speedup_verified=False)))
