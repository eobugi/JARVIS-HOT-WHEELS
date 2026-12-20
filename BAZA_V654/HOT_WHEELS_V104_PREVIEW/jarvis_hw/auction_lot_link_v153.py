"""Human link between a reviewed auction and a photo-lot, not image provenance."""
from .reviewed_auction_v130 import verify as verify_evidence
from .sold_evidence_v59 import validate_lot
from .transfer import encoded
from .workflow import digest


def bind(evidence,lot,now,*,confirmed=False):
    if confirmed is not True: raise ValueError('Confirm lot corresponds to listing')
    verify_evidence(evidence,now);cars=validate_lot(lot);r=evidence['review']
    if type(lot['declared_quantity']) is not int or lot['declared_quantity']!=r['quantity']: raise ValueError('Quantity mismatch')
    return dict(schema='jarvis-auction-lot-link-v153',evidence_sha256=digest(encoded(evidence)),lot_sha256=digest(encoded(lot)),listing_id=r['listing_id'],quantity=r['quantity'],reviewed_distinct=len(cars),bid_cents=r['bid_cents'],shipping_cents=r['shipping_cents'],linked_at=now,operator_confirmed=True,photo_provenance_verified=False,source_authenticated=False)


def verify(link,evidence,lot,now):
    verify_evidence(evidence,now)
    if bind(evidence,lot,link['linked_at'],confirmed=True)!=link: raise ValueError('Lot link mismatch')
    from .auction_watch_v119 import timestamp
    if timestamp(now)<timestamp(link['linked_at']): raise ValueError('Future lot link')
    return link
