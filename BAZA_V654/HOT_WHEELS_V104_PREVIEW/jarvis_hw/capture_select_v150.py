"""Select only a fresh committed candidate from the latest audited scheduled read."""
from .capture_audit_v148 import audit
from .capture_diff_v146 import compare
from .transfer import encoded
from .workflow import digest
from .auction_watch_v119 import timestamp


def select(cfg, directory, listing_id, now):
    a=audit(cfg,directory)
    if not a['ok'] or a['unresolved'] or a['stopped'] or not a['records']:
        raise ValueError('No healthy current capture')
    r=a['records'][-1]
    if not 0 <= (timestamp(now)-timestamp(r['captured_at'])).total_seconds() <= 120:
        raise ValueError('Capture outside review window')
    view=compare(cfg,r,now)
    rows=[x for x in view['rows'] if x['id']==listing_id and x['review_candidate']]
    if len(rows)!=1: raise ValueError('No unique review candidate')
    x=rows[0]
    # Time-dependent display fields are excluded from immutable selection.
    return dict(schema='jarvis-capture-selection-v150',number=r['number'],config_sha256=r['config_sha256'],capture_sha256=digest(encoded(r)),raw_sha256=r['raw_sha256'],mode=r['mode'],listing_id=listing_id,title=x['title'],url=x['url'],total_cents=x['total_cents'],source_authenticated=False),r
