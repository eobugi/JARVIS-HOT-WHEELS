"""Human review of one exact, fresh capture; no alarm or purchasing actions."""
from . import ebay_trial_store_v222 as ledger
from .listing_review_v135 import candidates,review
from .auction_watch_v119 import cents

def options(path,manifest,mode,now):
    raw,cap=ledger.capture(path,manifest,mode);return candidates(raw,cap,now)

def confirm(path,manifest,mode,now,listing_id,quantity,bid,shipping,end,*,active=False,destination=False,confirmed=False):
    if any(v is not True for v in (active,destination,confirmed)) or not cents(bid) or not cents(shipping):raise ValueError('Explicit checks required')
    raw,cap=ledger.capture(path,manifest,mode);rows=[r for r in candidates(raw,cap,now) if r['id']==listing_id and r['review_possible']]
    if len(rows)!=1 or (rows[0]['bid_cents'],rows[0]['shipping_cents'],rows[0]['ends_at'])!=(bid,shipping,end):raise ValueError('Listing changed or unknown')
    ev=review(raw,cap,listing_id,quantity,now,confirmed=True)
    return dict(mode=mode,evidence=ev,operator_declared=True,source_authenticated=False,notification_sent=False)
