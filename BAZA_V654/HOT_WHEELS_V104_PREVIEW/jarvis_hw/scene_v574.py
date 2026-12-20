"""Opt-in V569 scan with in-place vector arithmetic and workspace diagnostics."""
from .scene_v569 import scan as baseline
from .workspace_v570 import scope
from .state_v508 import seal

def scan(raw,refs,**options):
    with scope() as state:
        result=baseline(raw,refs,**options)
        return seal(dict(result,workspace_diagnostics=dict(state,process_peak_measured=False)))
