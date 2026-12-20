"""Optional V579 preview extension, with pairwise evidence only."""
from collections import Counter
from .scene_v579 import scan as baseline
from .evidence_v580 import inspect
from .ambiguity_v575 import valid_score
from .state_v508 import seal

def evidence_report(report,quality_floor=.15):
    if not valid_score(quality_floor): raise ValueError('Invalid quality floor')
    rows=[inspect(r,quality_floor) for r in report.get('rows',[])]
    deferred=[inspect(r,quality_floor) for r in report.get('deferred',[])]
    counts=Counter(i for r in rows+deferred for i in r['pairwise_issues'])
    return seal(dict(report,rows=rows,deferred=deferred,pairwise_diagnostics={'issue_counts':dict(sorted(counts.items())), 'quality_floor':quality_floor,'calibrated':False,'accuracy_verified':False}))

def scan(raw,refs,*,quality_floor=.15,**options):
    if not valid_score(quality_floor): raise ValueError('Invalid quality floor')
    return evidence_report(baseline(raw,refs,**options),quality_floor)
