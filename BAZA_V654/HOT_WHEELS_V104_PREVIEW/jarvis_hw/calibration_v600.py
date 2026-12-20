"""Experimental offline calibration. No production policy or ranking changes."""
from collections import Counter
import re
from .calibration_v595 import evaluate, sweep, score


def audit_splits(calibration, holdout):
    """Check declared identities and exact source hashes, not semantic independence."""
    def keys(rows):
        ids, groups, hashes = set(), set(), set()
        for row in rows:
            for field in ('id', 'collection_id', 'source_sha256'):
                value = row.get(field)
                if not isinstance(value, str) or not value.strip() or value != value.strip():
                    raise ValueError('invalid provenance: '+field)
            if not re.fullmatch('[0-9a-f]{64}', row['source_sha256']):
                raise ValueError('invalid source hash')
            if row['id'] in ids:
                raise ValueError('duplicate case')
            ids.add(row['id']); groups.add(row['collection_id']); hashes.add(row['source_sha256'])
        if not ids:
            raise ValueError('empty split')
        return ids, groups, hashes
    a, b = keys(calibration), keys(holdout)
    if any(x & y for x, y in zip(a,b)):
        raise ValueError('split overlap in declared identity or source hash')
    return {'declared_overlap': False, 'source_hashes_verified': False, 'independence_verified': False}


def select_threshold(cases, thresholds, *, min_precision=.95, max_unknown_false_accept=.05, min_accepted=1):
    """Choose on calibration only. Reject unsupported constraints instead of guessing."""
    if not score(min_precision) or not score(max_unknown_false_accept):
        raise ValueError('invalid policy')
    if type(min_accepted) is not int or min_accepted < 1:
        raise ValueError('invalid minimum accepted')
    reports = sweep(cases, thresholds)
    eligible = [r for r in reports if r['known'] and r['unknown'] and r['accepted'] >= min_accepted
                and r['precision'] is not None and r['precision'] >= min_precision
                and r['unknown_false_accept_rate'] <= max_unknown_false_accept]
    chosen = max(eligible, key=lambda r:(r['accepted_correct'], r['precision'], -r['wrong_unknown'], r['threshold']), default=None)
    return {'selected': chosen, 'reports': reports, 'policy': {'min_precision':min_precision,'max_unknown_false_accept':max_unknown_false_accept,'min_accepted':min_accepted}}


def error_summary(cases, threshold):
    """Count mistakes separately from intentional abstentions; preserve variant IDs."""
    cases = list(cases)
    evaluate(cases, threshold)  # validates unique IDs and threshold
    pairs, reasons = Counter(), Counter()
    for c in cases:
        report = evaluate([c], threshold)
        top = c['result'].get('candidates', [])
        if report['wrong_known'] or report['wrong_unknown']:
            pairs[(c['truth'], top[0]['variant'])] += 1
        if report['withheld']:
            reasons.update(report['reasons'])
    return {'confusions':[{'truth':a,'predicted':b,'count':n} for (a,b),n in sorted(pairs.items(),key=lambda x:(-x[1],str(x[0])))], 'withheld_reasons':dict(reasons)}


def run_trial(calibration, holdout, thresholds, **policy):
    calibration, holdout = list(calibration), list(holdout)
    audit = audit_splits(calibration, holdout)
    choice = select_threshold(calibration, thresholds, **policy)
    selected = choice['selected']
    # Holdout is evaluated at exactly one threshold; never used to reselect it.
    validation = evaluate(holdout, selected['threshold']) if selected else None
    return {'audit':audit, 'calibration':choice, 'holdout':validation,
            'holdout_errors':error_summary(holdout, selected['threshold']) if selected else None,
            'calibrated':False,'production_change':False}
