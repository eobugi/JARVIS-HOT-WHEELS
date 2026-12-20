"""Canonical offline report checksum, not a signature or evidence of execution."""
import json
from hashlib import sha256
from hmac import compare_digest


def _digest(report):
    return sha256(json.dumps(report,sort_keys=True,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode()).hexdigest()


def seal(report):
    # Round-trip to detach the snapshot and ensure it contains JSON values only.
    snapshot=json.loads(json.dumps(report,ensure_ascii=False,allow_nan=False))
    return dict(report=snapshot,sha256=_digest(snapshot),authenticated=False)


def verify(envelope):
    try:
        return envelope['authenticated'] is False and compare_digest(envelope['sha256'],_digest(envelope['report']))
    except (KeyError,TypeError,ValueError): return False
