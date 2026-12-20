"""Describe audited confusion pairs; never select training examples from holdout."""
from collections import Counter
from .dataset_v689 import audit
from .evaluation_v668 import seal


def confusion(before, after, comparison):
    report = audit(before, after, comparison)['report']
    counts = Counter()
    for row in report['review']:
        d = row['after']
        if d['outcome'] in ('wrong_known', 'wrong_unknown'):
            counts[(row['truth'], d['predicted'])] += 1
    pairs = [dict(truth=t, predicted=p, count=n) for (t,p),n in sorted(counts.items(), key=lambda item: (-item[1], str(item[0]))) ]
    return seal(dict(version='V690', comparison_sha256=report['comparison_sha256'], confusion_pairs=pairs, audit_only=True, holdout_tuning_allowed=False))
