"""Require matching dataset bytes and frozen protocol before paired comparison."""
from .dataset_v680 import ledger
from .dataset_v670 import _hash


def compatible(before,after):
    a,x,left=ledger(before); b,y,right=ledger(after)
    if a['manifest_sha256']!=b['manifest_sha256'] or not _hash(a['manifest_sha256']): raise ValueError('dataset mismatch')
    if x['trial_spec']!=y['trial_spec']: raise ValueError('protocol mismatch')
    for r in (a,b):
        if not _hash(r['runtime']['source_sha256']): raise ValueError('source fingerprint missing')
    return a,b,x,y,left,right
