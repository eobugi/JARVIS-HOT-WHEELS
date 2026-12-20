"""Conservative, experimental quality-aware review diagnostics."""
from collections import Counter
from .ambiguity_v575 import valid_score


def inspect(row):
    candidates=row.get('candidates',[])
    evidence=row.get('reference_quality_evidence',[])
    issues=set(row.get('variant_review_issues',[])) | set(row.get('pairwise_issues',[]))
    if not candidates: issues.add('no_candidate')
    else:
        first=candidates[0]
        if not valid_score(first.get('combined')): issues.add('invalid_top_score')
        if not evidence or not first.get('sha256') or evidence[0].get('sha256')!=first.get('sha256'):
            issues.add('quality_evidence_unaligned')
        else:
            issues.update(evidence[0].get('issues',[]))
            if evidence[0].get('metrics') is None: issues.add('reference_quality_unknown')
        if first.get('reviewed') is not True: issues.add('unreviewed_reference')
    return dict(row,quality_review_issues=sorted(issues),quality_review_ready=not issues,
                confirmed=False,valuation_allowed=False)


def summarize(rows):
    return dict(total=len(rows),ready=sum(r['quality_review_ready'] is True for r in rows),
                issue_counts=dict(sorted(Counter(i for r in rows for i in r['quality_review_issues']).items())),
                calibrated=False,accuracy_verified=False)
