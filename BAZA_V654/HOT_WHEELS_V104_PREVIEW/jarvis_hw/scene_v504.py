"""Opt-in local scan with aggregate pixel limit and diagnostics."""
from .query_v497 import identity
from .resources_v500 import preflight
from .timing_v501 import measured
from .parent_v502 import exclude_parent
from .report_v503 import diagnostics
from .scene_v499 import scan as baseline

def scan(raw,refs):
    identity(raw)
    (refs,pixels),preflight_s=measured(preflight,refs)
    refs,excluded=exclude_parent(raw,refs)
    report,scan_s=measured(baseline,raw,refs)
    return diagnostics(report,pixels,excluded,preflight_s,scan_s)
