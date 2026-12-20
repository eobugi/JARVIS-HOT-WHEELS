"""Read-only operator view and exact approval inputs for a single listing."""
from . import reviewed_auction_v130 as r
from .ebay_browse_v128 import parse
from .auction_watch_v119 import timestamp
from .workflow import digest


def candidates(raw, captured_at, now):
    age=(timestamp(now)-timestamp(captured_at)).total_seconds()
    if not 0<=age<=120: raise ValueError('Stale capture')
    rows=parse(r._json(raw))['rows']
    return [dict(x, review_possible=(x['bid_cents'] is not None and x['shipping_cents'] is not None and x['ends_at'] is not None and timestamp(x['ends_at'])>timestamp(now))) for x in rows]


def review(raw, captured_at, listing_id, quantity, now, *, confirmed=False):
    if confirmed is not True: raise ValueError('Operator review required')
    rows=[x for x in candidates(raw,captured_at,now) if x['id']==listing_id and x['review_possible']]
    if len(rows)!=1: raise ValueError('No reviewable listing')
    x=rows[0]
    return r.build(raw,captured_at,dict(raw_sha256=digest(raw),listing_id=listing_id,reviewed_at=now,quantity=quantity,shipping_cents=x['shipping_cents'],bid_cents=x['bid_cents'],active_confirmed=True,shipping_for_destination_confirmed=True,quantity_confirmed=True,ends_at=x['ends_at'],title=x['title']),now)
