"""Opt-in local preview; retains downstream validation and no-action gate."""
from .curation_v521 import prepare
from .group_v516 import group
from .audit_v522 import verify
from .report_v523 import diagnostics
from .report_v512 import timing
from .state_v508 import seal
from .scene_v504 import scan as baseline
from .timing_v501 import measured

def scan(raw,refs):
    (pairs,pre),t1=measured(prepare,raw,refs)
    (rows,counts),t2=measured(group,pairs)
    audit=verify(pre,counts)
    report,t3=measured(baseline,raw,rows)
    return seal(dict(report,precuration=audit,reference_volume=diagnostics(audit),stage_timing=timing(t1,t2,t3)))
