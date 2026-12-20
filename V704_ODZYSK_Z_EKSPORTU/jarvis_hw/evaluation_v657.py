"""Validate explicitly supplied single-object ground truth, without guessing labels."""
def labels(rows, refs):
    known={r.get('variant') for r in refs if isinstance(r.get('variant'),str) and r['variant'].strip()}
    for r in rows:
        if 'truth' not in r or r.get('label_reviewed') is not True or r.get('single_object') is not True:
            raise ValueError('reviewed single-object label required')
        if 'result' in r: raise ValueError('precomputed predictions not accepted')
        truth=r['truth']
        if truth is not None and (not isinstance(truth,str) or truth not in known):
            raise ValueError('known label must match bank; use explicit null only for verified out-of-bank object')
    return len(rows)
