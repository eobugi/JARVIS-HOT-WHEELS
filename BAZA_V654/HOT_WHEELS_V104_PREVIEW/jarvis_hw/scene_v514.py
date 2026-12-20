"""Opt-in local preview; retains downstream validation and action blocks."""
from .curation_v510 import prepare
from .group_v506 import group
from .audit_v511 import verify
from .report_v512 import timing
from .state_v508 import seal
from .scene_v504 import scan as baseline
from .timing_v501 import measured

def scan(raw,refs):
    (refs,pre),t1=measured(prepare,raw,refs)
    (refs,counts),t2=measured(group,refs)
    audit=verify(pre,counts)
    report,t3=measured(baseline,raw,refs)
    return seal(dict(report,precuration=dict(audit,seconds=t1,speedup_verified=False),stage_timing=timing(t1,t2,t3)))
