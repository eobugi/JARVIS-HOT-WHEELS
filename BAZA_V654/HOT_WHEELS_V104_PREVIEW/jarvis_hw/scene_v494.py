"""Opt-in V494 local scan. No network or action authorizations."""
from hashlib import sha256
from .scene_v489 import scan as baseline
from .dedup_v491 import curate
from .binding_v492 import verify

def scan(raw,refs):
    if not isinstance(raw,bytes) or len(raw)>20_000_000: raise ValueError('Query byte limit/type')
    kept,audit=curate(refs,sha256(raw).hexdigest())
    report=baseline(raw,kept)
    rows=[verify(r,kept) for r in report['rows']]
    deferred=[verify(r,kept) for r in report['deferred']]
    return dict(report,rows=rows,deferred=deferred,reference_audit=audit,confirmed=False,valuation_allowed=False)
