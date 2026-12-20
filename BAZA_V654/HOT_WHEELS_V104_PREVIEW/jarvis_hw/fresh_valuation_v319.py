"""Fresh German sold-comparison policy, offline. No sale source is authenticated by this module."""
from collections import Counter, defaultdict
from decimal import Decimal, ROUND_HALF_UP
from statistics import median
from urllib.parse import urlsplit
from .sold_evidence_v59 import verify, validate_lot, identity, money, iso
from .purchase_scenarios_v61 import _plan_with_coverage
from .workflow import digest, read_input
from .transfer import encoded, write_new

# V315: strictly disjoint age buckets, from the declared analysis date.
def age_band(sold_date, as_of):
    n=(iso(as_of)-iso(sold_date)).days
    if n<0: raise ValueError('Future sale')
    return 'recent_7' if n<=7 else 'supplement_8_30' if n<=30 else 'history_31_90' if n<=90 else 'older_than_90'

# V316: revalidate evidence and retain exclusion reasons, never reuse duplicates.
def collect(lot,packets,as_of,*,purchase_id=None):
    end=iso(as_of); validate_lot(lot)
    if not isinstance(packets,list) or len(packets)>100: raise ValueError('Invalid evidence set')
    rows=[]
    for packet in packets:
        if iso(packet['as_of'])>end: raise ValueError('Future evidence packet')
        rows.extend(verify(lot,packet))
    counts=Counter(r['listing_id'] for r in rows); groups=defaultdict(list); excluded=[]; historical=[]
    for r in rows:
        band=age_band(r['sold_date'],as_of)
        item=dict(listing_id=r['listing_id'],identity=r['identity'],sold_date=r['sold_date'],item_eur=str(money(r['item_eur'])),shipping_eur=str(money(r['shipping_eur'])),band=band,url=r['url'])
        if counts[r['listing_id']]>1: reason='repeated_listing'
        elif purchase_id is not None and r['listing_id']==purchase_id: reason='purchase_listing'
        elif urlsplit(r['url']).hostname not in ('www.ebay.de','ebay.de'): reason='foreign_market_url'
        elif band in ('history_31_90','older_than_90'): reason=band
        else: reason=None
        if reason:
            excluded.append(dict(item,reason=reason))
            if reason=='history_31_90': historical.append(item)
        else: groups[r['identity']].append(item)
    return groups,excluded,historical

# V317: per exact reviewed identity; sufficient recent sample wins over older sales.
def coverage(lot,packets,as_of,*,min_sales=3,purchase_id=None):
    if type(min_sales) is not int or not 2<=min_sales<=100: raise ValueError('Invalid sample minimum')
    cars=validate_lot(lot);groups,excluded,historical=collect(lot,packets,as_of,purchase_id=purchase_id)
    result=[]
    for c in cars:
        ident=identity(c); rows=groups[ident]
        recent=[r for r in rows if r['band']=='recent_7']; supplement=[r for r in rows if r['band']=='supplement_8_30']
        selected=recent if len(recent)>=min_sales else recent+supplement
        basis='recent_7' if len(recent)>=min_sales else 'mixed_30' if recent and len(selected)>=min_sales else 'supplement_only_30' if len(selected)>=min_sales else 'insufficient'
        prices=sorted(money(r['item_eur']) for r in selected)
        stats=dict(low=str(prices[0]),median=str(median(prices).quantize(Decimal('.01'),rounding=ROUND_HALF_UP)),high=str(prices[-1])) if len(prices)>=min_sales else None
        result.append(dict(sku=c.sku,identity=ident,model=c.casting,samples=len(prices),listing_ids=sorted(r['listing_id'] for r in selected),observed_item_eur=stats,basis=basis,recent_samples=len(recent),supplement_samples=len(supplement),selected_sales=sorted(selected,key=lambda r:(r['sold_date'],r['listing_id'])),unused_supplement_ids=sorted(r['listing_id'] for r in supplement) if basis=='recent_7' else [],missing_sales=max(0,min_sales-len(prices))))
    priced=sum(r['observed_item_eur'] is not None for r in result)
    return dict(schema='jarvis-fresh-coverage-v317',lot_sha256=digest(encoded(lot)),as_of=as_of,max_age=30,min_sales=min_sales,declared=lot['declared_quantity'],reviewed_distinct=len(cars),priced=priced,unpriced=lot['declared_quantity']-priced,rows=result,excluded=excluded,historical_only=historical,market_policy='ebay.de URL; exact variant and market still require human review',source_verified=False,physical_count_confirmed=False,pricing_approved=False)

# V318: conservative existing profit calculation, with fresh coverage only.
def plan(lot,packets,as_of,costs,scenarios,*,min_sales=3,purchase_id=None):
    cov=coverage(lot,packets,as_of,min_sales=min_sales,purchase_id=purchase_id)
    result=_plan_with_coverage(lot,cov,costs,scenarios)
    result['schema']='jarvis-fresh-purchase-scenarios-v318'
    result['automatic_bid']=False
    result['purchase_approved']=False
    return result

# V319: existing reviewed auction binding; CLI also supports standalone price checks.
def auction_estimate(link,evidence,lot,packets,now,cost_assumptions,scenarios,*,min_sales=3):
    from .auction_lot_link_v153 import verify as verify_link
    from .auction_watch_v119 import timestamp
    r=verify_link(link,evidence,lot,now)
    fields={'other','fee_percent','fee_fixed_per_order','packing_per_order','outbound_per_order','target_profit'}
    if not isinstance(cost_assumptions,dict) or set(cost_assumptions)!=fields: raise ValueError('Explicit cost assumptions required')
    costs=dict(cost_assumptions,purchase=str(Decimal(r['bid_cents'])/100),inbound=str(Decimal(r['shipping_cents'])/100))
    result=plan(lot,packets,timestamp(now).date().isoformat(),costs,scenarios,min_sales=min_sales,purchase_id=r['listing_id'])
    if any(x['listing_id']==r['listing_id'] for x in result['coverage']['excluded']):
        raise ValueError('Purchase auction cannot be a sold comparison')
    for s in result['scenarios']:
        if not s['assumed_sold']: s['forecast']=None
        ceiling=s['partial_scenario_ceiling_eur'];s['headroom_eur']=str(Decimal(ceiling)-Decimal(costs['purchase'])) if ceiling is not None else None
    result.update(schema='jarvis-fresh-auction-estimate-v319',listing_id=r['listing_id'],link_sha256=digest(encoded(link)),costs=costs,source_verified=False,pricing_approved=False,purchase_approved=False,automatic_bid=False)
    return result

def main():
    import argparse,json
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='cmd',required=True)
    for cmd in ('coverage','plan','auction'):
        a=sub.add_parser(cmd);a.add_argument('lot');a.add_argument('--packet',action='append',default=[]);a.add_argument('--min-sales',type=int,default=3);a.add_argument('--out',required=True)
        if cmd=='auction':
            a.add_argument('--link',required=True);a.add_argument('--evidence',required=True);a.add_argument('--now',required=True)
        else:a.add_argument('--as-of',required=True)
        if cmd!='coverage':a.add_argument('--costs',required=True);a.add_argument('--scenarios',required=True)
    a=p.parse_args();load=lambda p:json.loads(read_input(p));lot=load(a.lot);packets=[load(x) for x in a.packet];kw=dict(min_sales=a.min_sales)
    if a.cmd=='coverage':r=coverage(lot,packets,a.as_of,**kw)
    elif a.cmd=='plan':r=plan(lot,packets,a.as_of,load(a.costs),load(a.scenarios),**kw)
    else:r=auction_estimate(load(a.link),load(a.evidence),lot,packets,a.now,load(a.costs),load(a.scenarios),**kw)
    write_new(a.out,r);print(a.out)
if __name__=='__main__':main()
