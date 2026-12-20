"""Optional quality-aware review preview. Preserve ranking and action gates."""
from .scene_v589 import scan as baseline
from .quality_review_v590 import inspect,summarize
from .state_v508 import seal

def quality_review_report(report):
    rows=[inspect(r) for r in report.get('rows',[])]
    deferred=[inspect(r) for r in report.get('deferred',[])]
    return seal(dict(report,rows=rows,deferred=deferred,quality_review_diagnostics=summarize(rows+deferred)))

def scan(raw,refs,**options):
    return quality_review_report(baseline(raw,refs,**options))
