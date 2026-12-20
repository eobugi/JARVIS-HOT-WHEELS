"""Descriptive review totals; never change labels, thresholds or release decisions."""
from collections import Counter


def summarize(queue,total):
    flags=Counter(); collections=Counter()
    for r in queue:
        flags.update(r['flags']); collections[r['collection_id']]+=1
    return dict(total_cases=total,review_cases=len(queue),not_flagged=total-len(queue),flags=dict(sorted(flags.items())),collections=dict(sorted(collections.items())),flags_overlap=True,manual_review_required=bool(queue),holdout_tuning_allowed=False)
