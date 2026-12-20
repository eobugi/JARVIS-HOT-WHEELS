"""Opt-in V584 extension. Keep candidate ordering and all action gates."""
from collections import Counter
from .scene_v584 import scan as baseline
from .reference_quality_v585 import catalog,annotate
from .state_v508 import seal

def quality_report(report,metrics):
    rows=[annotate(r,metrics) for r in report.get('rows',[])]
    deferred=[annotate(r,metrics) for r in report.get('deferred',[])]
    evidence=[e for r in rows+deferred for e in r['reference_quality_evidence']]
    counts=Counter(i for e in evidence for i in e['issues'])
    return seal(dict(report,rows=rows,deferred=deferred,reference_quality_diagnostics=dict(
        measured_unique_images=len(metrics),candidate_occurrences=len(evidence),issue_counts=dict(sorted(counts.items())),calibrated=False,accuracy_verified=False)))

def scan(raw,refs,**options):
    refs,metrics=catalog(refs)
    return quality_report(baseline(raw,refs,**options),metrics)
