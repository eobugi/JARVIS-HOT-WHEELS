"""Retrospective scenarios using a frozen cost, never an actionable current bid."""
from decimal import Decimal
from .valuation_snapshot_v160 import verify
from .research_queue_v157 import packets,queue
from .purchase_scenarios_v61 import plan
from .auction_watch_v119 import timestamp
from .sold_evidence_v59 import iso,verify as verify_sales
from .workflow import digest
from .transfer import encoded

FIELDS={'other','fee_percent','fee_fixed_per_order','packing_per_order','outbound_per_order','target_profit'}
def evaluate(snapshot,inputs,as_of,costs,scenarios,*,max_age=90,min_sales=3):
    s=verify(snapshot);link=s['link'];lot=s['lot'];frozen_day=timestamp(s['frozen_at']).date()
    if iso(as_of)<frozen_day:raise ValueError('Analysis date precedes frozen price')
    if not isinstance(costs,dict) or set(costs)!=FIELDS:raise ValueError('Explicit cost assumptions required')
    assumed=dict(costs,purchase=str(Decimal(link['bid_cents'])/100),inbound=str(Decimal(link['shipping_cents'])/100))
    p=packets(lot,inputs)
    if any(row['listing_id']==link['listing_id'] for packet in p for row in verify_sales(lot,packet)):
        raise ValueError('Historical purchase auction cannot be a sold comparison')
    r=plan(lot,p,as_of,assumed,scenarios,max_age=max_age,min_sales=min_sales)
    q=queue(lot,inputs,as_of,max_age=max_age,min_sales=min_sales)
    if r['coverage']!=q['coverage']:raise ValueError('Coverage mismatch')
    rows=[]
    for row in r['scenarios']:
        rows.append(dict(assumptions=row['assumptions'],assumed_sold=row['assumed_sold'],unsold_or_unpriced=row['unsold_or_unpriced'],forecast=row['forecast'] if row['assumed_sold'] else None,hypothetical_historical_ceiling_eur=row['partial_scenario_ceiling_eur']))
    return dict(schema='jarvis-historical-valuation-v161',snapshot_sha256=digest(encoded(s)),inputs_sha256=digest(encoded(inputs)),mode=s['mode'],listing_id=link['listing_id'],title=s['approval']['selection']['title'],frozen_at=s['frozen_at'],analysis_as_of=as_of,historical_bid_cents=link['bid_cents'],historical_shipping_cents=link['shipping_cents'],costs=assumed,coverage=r['coverage'],research=q,scenarios=rows,source_authenticated=False,live_price_known=False,pricing_approved=False,purchase_approved=False,push=False,bid=False,notice='Analiza historyczna. Cena aukcji zamrożona, nie jest ceną aktualną ani ceną sprzedaży. Scenariusze częściowe; dane deklarowane, nie uwierzytelnione.')
