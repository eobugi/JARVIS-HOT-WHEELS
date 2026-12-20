"""Reuse V59-V61 actual sold evidence workflow; no ask prices as resale data."""
from decimal import Decimal
from .auction_lot_link_v153 import verify
from .purchase_scenarios_v61 import plan
from .sold_evidence_v59 import verify as verify_sales
from .auction_watch_v119 import timestamp
from .transfer import encoded
from .workflow import digest


def estimate(link,evidence,lot,packets,now,cost_assumptions,scenarios,*,max_age=90,min_sales=3):
    r=verify(link,evidence,lot,now)
    if not isinstance(packets,list) or len(packets)>100: raise ValueError('Invalid evidence set')
    if any(s['listing_id']==r['listing_id'] for p in packets for s in verify_sales(lot,p)):
        raise ValueError('Purchase auction cannot be a sold comparison')
    fields={'other','fee_percent','fee_fixed_per_order','packing_per_order','outbound_per_order','target_profit'}
    if not isinstance(cost_assumptions,dict) or set(cost_assumptions)!=fields: raise ValueError('Explicit cost assumptions required; bid and inbound derived from capture')
    # Date based on UTC timestamp; earlier sold records required by V59/60.
    as_of=timestamp(now).date().isoformat()
    costs=dict(cost_assumptions,purchase=str(Decimal(r['bid_cents'])/100),inbound=str(Decimal(r['shipping_cents'])/100))
    result=plan(lot,packets,as_of,costs,scenarios,max_age=max_age,min_sales=min_sales)
    rows=[]
    for s in result['scenarios']:
        ceiling=s['partial_scenario_ceiling_eur']
        rows.append(dict(name=s['assumptions']['name'],assumed_sold=s['assumed_sold'],partial_bid_ceiling_eur=ceiling,headroom_eur=str(Decimal(ceiling)-Decimal(costs['purchase'])) if ceiling is not None else None,forecast=s['forecast'] if s['assumed_sold'] else None))
    return dict(schema='jarvis-auction-valuation-v154',listing_id=r['listing_id'],link_sha256=digest(encoded(link)),as_of=as_of,current_bid_cents=r['bid_cents'],inbound_cents=r['shipping_cents'],coverage=result['coverage'],scenarios=rows,assumptions=costs,source_verified=False,pricing_approved=False,purchase_approved=False,automatic_bid=False)
