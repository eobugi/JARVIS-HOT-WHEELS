"""Bind a V24 watchlist offer to a V18 sheet and replayable V66 inputs. Offline only."""
from copy import deepcopy
from dataclasses import asdict
from .purchase_report_v66 import build
from .sold_evidence_v59 import validate_lot, canonical_item, iso, money, verify
from .transfer import encoded
from .workflow import digest
from app.search import Lot

FLAGS=('quantity_confirmed','condition_confirmed','photos_complete','transport_confirmed','availability_confirmed','whole_lot_price_confirmed')
FIELDS={'offer','lot','packets','as_of','costs','scenarios','options','max_age','min_sales','seller_checks','note'}

def create(inputs):
    if not isinstance(inputs,dict) or set(inputs)!=FIELDS:raise ValueError('Invalid session inputs')
    i=deepcopy(inputs); offer=Lot(**i['offer']);url,key=canonical_item(offer.url)
    if offer.items:raise ValueError('Use unowned V18 sheet, not existing inventory SKUs')
    if iso(offer.observed_on)>iso(i['as_of']):raise ValueError('Future offer')
    validate_lot(i['lot'])
    if offer.quantity!=i['lot']['declared_quantity'] or money(offer.purchase)!=money(i['costs']['purchase']):raise ValueError('Offer quantity or whole price changed')
    if not isinstance(i['seller_checks'],dict) or set(i['seller_checks'])!=set(FLAGS) or any(type(v) is not bool for v in i['seller_checks'].values()):raise ValueError('Explicit seller checks required')
    if not isinstance(i['note'],str) or not i['note'].strip() or len(i['note'])>1000:raise ValueError('Source note required')
    if money(offer.inbound)!=0 and not any(o.get('mode')=='delivery' and money(o.get('delivery_eur'))==money(offer.inbound) for o in i['options']):raise ValueError('Recorded V24 delivery quote must appear among V66 options')
    for packet in i['packets']:
        if any(r['listing_id']==key for r in verify(i['lot'],packet)):raise ValueError('Purchase offer is not an individual sold comparison')
    report=build(i['lot'],i['packets'],i['as_of'],i['costs'],i['scenarios'],i['options'],max_age=i['max_age'],min_sales=i['min_sales'])
    return dict(schema='jarvis-lot-session-v67',inputs=i,inputs_sha256=digest(encoded(i)),listing_id=key,canonical_url=url,report=report,source_verified=False,purchase_approved=False)

def validate(session):
    if not isinstance(session,dict) or session!=create(session.get('inputs')):raise ValueError('Session changed; rebuild from original inputs')
    return session
