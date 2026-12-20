"""Opt-in local preview with early cross-encoding grouping; no actions."""
from .curation_v515 import prepare
from .group_v516 import group
from .audit_v517 import verify
from .report_v518 import volume
from .report_v512 import timing
from .state_v508 import seal
from .scene_v504 import scan as baseline
from .timing_v501 import measured

def scan(raw,refs):
    (pairs,pre),t1=measured(prepare,raw,refs)
    (refs,counts),t2=measured(group,pairs)
    audit=verify(pre,counts)
    report,t3=measured(baseline,raw,refs)
    return seal(dict(report,precuration=audit,reference_volume=volume(audit),stage_timing=timing(t1,t2,t3)))
