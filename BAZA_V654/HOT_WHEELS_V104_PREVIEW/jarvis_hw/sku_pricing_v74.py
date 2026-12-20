"""Per-unit cost and conservative price floor; no unreviewed market price."""
from decimal import Decimal,ROUND_CEILING
from .stock_verify_v72 import verify
from .item_review_v73 import validate
from .sold_evidence_v59 import iso,money
from .price_coverage_v60 import coverage
from .transfer import encoded
from .workflow import digest
from app.profit import Costs,evaluate,CENT

def prepare(root,review,decisions):
    stock=verify(root);validate(root,review)
    if not isinstance(decisions,dict) or set(decisions)!={'review_sha256','as_of','costs','rows'} or decisions['review_sha256']!=digest(encoded(review)):raise ValueError('Wrong pricing binding')
    if iso(decisions['as_of'])<iso(review['input']['as_of']):raise ValueError('Pricing predates review')
    costs=decisions['costs']
    if set(costs)!={'fee_percent','fee_fixed_per_order','packing_per_order','outbound_per_order','target_profit'}:raise ValueError('Explicit cost assumptions required')
    Costs(purchase='0',inbound='0',other='0',**costs)  # validate even when there are no selected rows
    sess=stock['session']['inputs'];cov=coverage(sess['lot'],sess['packets'],decisions['as_of'],max_age=sess['max_age'],min_sales=sess['min_sales'])
    mapped=stock['receipt']['sku_map'];market={mapped[r['sku']]:r for r in cov['rows']};units={r['sku']:r for r in stock['stock']};reviewed={r['sku'] for r in review['rows']};seen=set();out=[]
    if not isinstance(decisions['rows'],list) or len(decisions['rows'])>len(reviewed):raise ValueError('Invalid prices')
    for r in decisions['rows']:
        if set(r)!={'sku','price_eur','basis','note','reviewed'} or r['reviewed'] is not True:raise ValueError('Explicit pricing review required')
        sku=r['sku'];note=r['note']
        if sku not in reviewed or sku in seen or not isinstance(note,str) or not note.strip() or len(note)>1000:raise ValueError('Invalid price decision')
        seen.add(sku);price=money(r['price_eur']);m=market[sku];stats=m['observed_item_eur']
        if price<=0 or r['basis'] not in ('manual_asking','observed_low','observed_median','observed_high'):raise ValueError('Invalid price/basis')
        if r['basis']!='manual_asking' and (not stats or price!=money(stats[r['basis'][9:]])):raise ValueError('Price does not match eligible evidence')
        c=Costs(purchase=units[sku]['cost_eur'],inbound='0',other='0',**costs);f=evaluate(c,[price],1)
        target=c.target_profit;rate=c.fee_percent/100
        # Upper-rounded fee is bounded by exact fee plus one cent; sufficient floor, not necessarily mathematical minimum.
        floor=((c.purchase+c.fee_fixed_per_order+c.packing_per_order+c.outbound_per_order+target+CENT)/(1-rate)).quantize(CENT,rounding=ROUND_CEILING)
        out.append(dict(sku=sku,price_eur=str(price),basis=r['basis'],price_source=r['basis']+': '+note.strip(),cost_eur=units[sku]['cost_eur'],conservative_target_price_eur=str(floor),forecast_profit_eur=str(f['profit_before_tax_eur']),target_met=f['profit_before_tax_eur']>=target,market_samples=m['samples'],observed_item_eur=stats,market_listing_ids=m['listing_ids']))
    return dict(schema='jarvis-sku-pricing-v74',review_sha256=digest(encoded(review)),input=decisions,rows=out,pending=sorted(reviewed-seen),cost_model='one unit per order; receipt cost includes inbound; no buyer shipping revenue; before tax',source_verified=False,pricing_review_declared=True,publish_permitted=False)

def validate_packet(root,review,packet):
    if packet!=prepare(root,review,packet['input']):raise ValueError('Pricing changed')
    return packet
