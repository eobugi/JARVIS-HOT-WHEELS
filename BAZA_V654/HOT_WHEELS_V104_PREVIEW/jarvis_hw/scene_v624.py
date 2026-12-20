"""Optional marking diagnostics; original ranking preserved."""
from .scene_v619 import scan as baseline
from .detail_v620 import assess,summarize
from .state_v508 import seal
from .ambiguity_v575 import valid_score

def scan(raw,refs,*,orientation_margin=.15,**options):
    if not valid_score(orientation_margin): raise ValueError('Invalid margin')
    report=baseline(raw,refs,**options)
    rows=[assess(r,orientation_margin) for r in report.get('rows',[])]
    deferred=[assess(r,orientation_margin) for r in report.get('deferred',[])]
    return seal(dict(report,rows=rows,deferred=deferred,orientation_diagnostics=summarize(rows+deferred)))
