"""Experimental quality-aware fusion; never authorizes actions."""
from collections import Counter
from .fusion_v645 import inspect as fusion
from .reference_quality_v585 import annotate
from .state_v508 import seal
from .ambiguity_v575 import valid_score


def inspect(row, metrics, margin=.15):
    row = annotate(fusion(row, margin), metrics)
    pair = row['reference_quality_evidence'][:2]
    issues = sorted({i for e in pair for i in e['issues']})
    base = row['fusion_diagnostics']['status']
    if len(pair) != 2:
        issues.append('insufficient_references')
    status = base
    if base in ('agreement', 'rank_conflict') and issues:
        status = 'quality_limited'
    # Do not hide conflicts merely because the images are weak.
    return dict(row, reliability_diagnostics=dict(status=status, base_status=base,
                issues=issues, reviewed_pair=len(pair)==2 and not issues,
                calibrated=False, accuracy_verified=False), confirmed=False,
                valuation_allowed=False)


def report(result, metrics, margin=.15):
    if not valid_score(margin):
        raise ValueError('Invalid reliability margin')
    rows = [inspect(r, metrics, margin) for r in result.get('rows', [])]
    deferred = [inspect(r, metrics, margin) for r in result.get('deferred', [])]
    data = [r['reliability_diagnostics'] for r in rows+deferred]
    return seal(dict(result, rows=rows, deferred=deferred,
                     reliability_summary=dict(total=len(data),
                         statuses=dict(Counter(d['status'] for d in data)),
                         issues=dict(Counter(i for d in data for i in d['issues'])),
                         calibrated=False, accuracy_verified=False)))
