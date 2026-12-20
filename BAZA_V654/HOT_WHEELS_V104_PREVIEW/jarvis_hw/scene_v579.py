"""Opt-in V574 scan plus ambiguity diagnostics; preserves earlier review states."""
from collections import Counter
from .scene_v574 import scan as baseline
from .ambiguity_v575 import assess,valid_score
from .state_v508 import seal

def review_report(report,margin=.08):
    if not valid_score(margin): raise ValueError('Invalid review margin')
    rows=[assess(r,margin) for r in report.get('rows',[])]
    deferred=[assess(r,margin) for r in report.get('deferred',[])]
    counts=Counter(i for r in rows+deferred for i in r['variant_review_issues'])
    return seal(dict(report,rows=rows,deferred=deferred,variant_diagnostics={'issue_counts':dict(sorted(counts.items())), 'rows_with_issues':sum(bool(r['variant_review_issues']) for r in rows+deferred),'margin':margin,'calibrated':False,'accuracy_verified':False}))

def scan(raw,refs,*,review_margin=.08,**options):
    if not valid_score(review_margin): raise ValueError('Invalid review margin')
    return review_report(baseline(raw,refs,**options),review_margin)
