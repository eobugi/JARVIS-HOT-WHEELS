"""Opt-in V509 local preview; no network or publication."""
from .curation_v505 import prepare
from .group_v506 import group
from .audit_v507 import audit
from .state_v508 import seal
from .scene_v504 import scan as baseline
from .timing_v501 import measured

def scan(raw, refs):
    (refs, pre), elapsed = measured(prepare, raw, refs)
    refs, counts = group(refs)
    report=baseline(raw,refs)
    return seal(dict(report, precuration=dict(audit(pre,counts), seconds=elapsed, speedup_verified=False)))
