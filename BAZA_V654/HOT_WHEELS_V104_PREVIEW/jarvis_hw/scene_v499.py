"""Opt-in local scan; experimental limits, no actions."""
from .budget_v495 import bounded
from .query_v497 import identity
from .leak_v498 import exclude
from .scene_v494 import scan as baseline

def scan(raw,refs):
    key=identity(raw)
    refs,count=exclude(bounded(refs),key)
    report=baseline(raw,refs)
    return dict(report,excluded_query_pixels=count,confirmed=False,valuation_allowed=False)
