"""Deterministic trial specification fingerprint; not an authenticated run log."""
import json
from hashlib import sha256
from .calibration_v595 import score


def freeze(calibration,holdout,refs,thresholds,policy):
    values=[]
    for t in thresholds:
        if len(values)>=128 or not score(t): raise ValueError('invalid threshold grid')
        values.append(float(t))
    if not values: raise ValueError('empty threshold grid')
    values=sorted(set(values))
    def cases(rows):
        # Preserve order: a different scan order is a different specification.
        return [{k:r[k] for k in ('id','collection_id','source_sha256','truth')} for r in rows]
    spec=dict(version='V664',calibration=cases(calibration),holdout=cases(holdout),references=[{k:r[k] for k in ('sha256','parent_sha256','collection_id','source','variant')} | {'reviewed':r.get('reviewed') is True} for r in refs],thresholds=values,policy=dict(policy))
    encoded=json.dumps(spec,sort_keys=True,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode('utf-8')
    return dict(sha256=sha256(encoded).hexdigest(),thresholds=values,specification=spec,authenticated=False)
