"""Offline collection discovery and partial valuation; no network, bids, or alerts."""
from decimal import Decimal
from .auction_watch_v119 import snapshot,timestamp,normalize,cents
from .auction_lot_link_v153 import verify as verify_link
from .fresh_valuation_v319 import auction_estimate
from .sold_evidence_v59 import validate_lot
from .transfer import encoded,write_new
from .workflow import digest,read_input
from app.profit import Costs,dec,count

# V325: unknown counts are candidates only with an explicit collection phrase.
def discover(current,policy,now):
    captured=snapshot(current);now_dt=timestamp(now)
    fields={'brand_aliases','collection_phrases','min_quantity','max_total_cents','min_remaining_seconds','max_remaining_seconds','max_snapshot_age_seconds','min_coverage_percent'}
    if not isinstance(policy,dict) or set(policy)!=fields:raise ValueError('Explicit collection policy required')
    for key in ('brand_aliases','collection_phrases'):
        terms=policy[key]
        if not isinstance(terms,list) or not 1<=len(terms)<=30 or any(not isinstance(t,str) or len(t)>100 or not normalize(t) for t in terms):raise ValueError('Invalid search terms')
    if type(policy['min_quantity']) is not int or not 2<=policy['min_quantity']<=1000 or not cents(policy['max_total_cents']) or type(policy['min_coverage_percent']) is not int or not 1<=policy['min_coverage_percent']<=100:raise ValueError('Invalid quantity, budget or coverage')
    if any(type(policy[k]) is not int or not 1<=policy[k]<=86400 for k in ('min_remaining_seconds','max_remaining_seconds','max_snapshot_age_seconds')) or policy['min_remaining_seconds']>policy['max_remaining_seconds']:raise ValueError('Invalid time limits')
    if not 0<=(now_dt-captured).total_seconds()<=min(120,policy['max_snapshot_age_seconds']):raise ValueError('Stale/future snapshot')
    out=[]
    for row in current['rows']:
        title=' '+normalize(row['title'])+' '
        aliases=[p for p in policy['brand_aliases'] if ' '+normalize(p)+' ' in title]
        terms=[p for p in policy['collection_phrases'] if ' '+normalize(p)+' ' in title]
        q=row['declared_quantity']; remaining=int((timestamp(row['ends_at'])-now_dt).total_seconds()) if row['ends_at'] else None
        total=row['bid_cents']+row['shipping_cents'] if row['bid_cents'] is not None and row['shipping_cents'] is not None else None
        reasons=[]
        if not aliases:reasons.append('brand_mismatch')
        if (q is None and not terms) or (q is not None and q<policy['min_quantity']):reasons.append('not_collection_or_below_quantity')
        if row['format']!='auction' or row['status']!='active':reasons.append('not_active_auction')
        if remaining is None or not policy['min_remaining_seconds']<=remaining<=policy['max_remaining_seconds']:reasons.append('outside_end_window_or_unknown')
        if total is None or total>policy['max_total_cents']:reasons.append('cost_over_limit_or_unknown')
        out.append(dict(id=row['id'],url=row['url'],title=row['title'],remaining_seconds=remaining,current_total_cents=total,declared_quantity=q,matched_aliases=aliases,matched_terms=terms,reasons=reasons,discovered=not reasons))
    return out

# V326: reviewed count and exact current listing; unresolved photo regions never count as cars.
def bind_collection(row,captured_at,bundle,now,min_quantity):
    if not isinstance(bundle,dict) or set(bundle)!={'link','evidence','lot','packets'}:raise ValueError('Review bundle schema')
    link,ev,lot=bundle['link'],bundle['evidence'],bundle['lot'];r=verify_link(link,ev,lot,now)
    review=ev['review']
    if timestamp(ev['captured_at'])!=timestamp(captured_at):raise ValueError('Different capture')
    if any(row[k]!=v for k,v in {'id':r['listing_id'],'title':review['title'],'bid_cents':r['bid_cents'],'shipping_cents':r['shipping_cents']}.items()) or timestamp(row['ends_at'])!=timestamp(review['ends_at']):raise ValueError('Snapshot and review mismatch')
    if row['status']!='active' or row['format']!='auction' or r['quantity']<min_quantity or row['declared_quantity'] not in (None,r['quantity']):raise ValueError('Collection quantity or status mismatch')
    validate_lot(lot);return r

# V327: all acquisition costs charged, unpriced cars contribute zero to scenario.
def price_collection(row,captured_at,bundle,now,costs,policy,*,discount,sell_percent,days,min_sales):
    bind_collection(row,captured_at,bundle,now,policy['min_quantity'])
    scenario=dict(name='conservative_collection',basis='low',sell_percent=sell_percent,discount_percent=discount,days=days)
    est=auction_estimate(bundle['link'],bundle['evidence'],bundle['lot'],bundle['packets'],now,costs,[scenario],min_sales=min_sales)
    c=est['coverage'];s=est['scenarios'][0];q=c['declared'];priced=c['priced'];ceiling=s['partial_scenario_ceiling_eur'];forecast=s['forecast']
    budget=Decimal(policy['max_total_cents']-row['shipping_cents'])/100
    effective=min(Decimal(ceiling),budget) if ceiling is not None else None
    eligible=forecast is not None and effective is not None and Decimal(row['bid_cents'])/100<=effective
    pending=sum(r['status']=='pending' for r in bundle['lot']['rows'])
    return dict(quantity=q,reviewed_distinct=c['reviewed_distinct'],unidentified=q-c['reviewed_distinct'],reviewed_unpriced=c['reviewed_distinct']-priced,priced=priced,unpriced=q-priced,pending_regions=pending,coverage_percent=str((Decimal(priced)*100/q).quantize(Decimal('.01'))),coverage_sufficient=priced*100>=q*policy['min_coverage_percent'],complete_valuation=priced==q and pending==0,assumed_sold=s['assumed_sold'],unsold_or_unpriced=s['unsold_or_unpriced'],forecast=forecast,maximum_bid_eur=str(effective.quantize(Decimal('.01'))) if effective is not None else None,headroom_eur=str((effective-Decimal(row['bid_cents'])/100).quantize(Decimal('.01'))) if effective is not None else None,eligible=eligible,rows=c['rows'],excluded_sales=c['excluded'],estimate_sha256=digest(encoded(est)),physical_count_confirmed=False)

# V328: full and partial rankings stay separate; missing evidence is never a bargain.
def search(current,policy,bundles,now,costs,*,discount='0',sell_percent='100',days=30,min_sales=3):
    discovery=discover(current,policy,now)
    if not isinstance(bundles,dict) or not set(bundles)<={r['id'] for r in current['rows']}:raise ValueError('Unbound review bundle')
    if not isinstance(costs,dict) or set(costs)!={'other','fee_percent','fee_fixed_per_order','packing_per_order','outbound_per_order','target_profit'}:raise ValueError('Explicit cost assumptions required')
    Costs(purchase='0',inbound='0',**costs);count(days)
    if dec(discount)>100 or not 0<dec(sell_percent)<=100 or type(min_sales) is not int or not 2<=min_sales<=100:raise ValueError('Invalid valuation policy')
    rows={r['id']:r for r in current['rows']};full=[];partial=[];review=[];excluded=[]
    for d in discovery:
        i=d['id'];d=dict(d,valuation=None)
        if not d['discovered']:excluded.append(dict(d,state='filtered'));continue
        if i not in bundles:review.append(dict(d,state='needs_listing_review'));continue
        try:v=price_collection(rows[i],current['captured_at'],bundles[i],now,costs,policy,discount=discount,sell_percent=sell_percent,days=days,min_sales=min_sales)
        except (ValueError,TypeError,KeyError,AttributeError,ArithmeticError,IndexError):review.append(dict(d,state='invalid_or_changed_evidence'));continue
        d['valuation']=v
        if not v['priced']:review.append(dict(d,state='needs_sold_comparisons'))
        elif not v['coverage_sufficient']:review.append(dict(d,state='insufficient_coverage'))
        elif not v['assumed_sold']:review.append(dict(d,state='no_assumed_sales'))
        elif not v['eligible']:
            # Missing value could change decision; never mark an incomplete lot unprofitable conclusively.
            (excluded if v['complete_valuation'] else review).append(dict(d,state='below_scenario_target'))
        elif v['complete_valuation']:full.append(dict(d,state='full_valuation_manual_review'))
        else:partial.append(dict(d,state='partial_valuation_manual_review'))
    for group in (full,partial):
        group.sort(key=lambda d:(-Decimal(d['valuation']['forecast']['profit_before_tax_eur']),-Decimal(d['valuation']['coverage_percent']),d['remaining_seconds'],d['id']))
        for n,d in enumerate(group,1):d['rank']=n
    review.sort(key=lambda d:(d['remaining_seconds'],d['id']));excluded.sort(key=lambda d:d['id'])
    return dict(schema='jarvis-collection-opportunities-v329',as_of=now,source=current['source'],snapshot_sha256=digest(encoded(current)),bundles_sha256=digest(encoded(bundles)),policy_sha256=digest(encoded(policy)),cost_assumptions=dict(costs),discount_percent=discount,sell_percent=sell_percent,days=days,min_sales=min_sales,ranked_full=full,ranked_partial=partial,review_queue=review,excluded=excluded,source_verified=False,prices_are_forecasts=True,unpriced_value_assumed_eur='0.00',purchase_approved=False,automatic_bid=False,notifications_sent=False,live_network=False)

# V329: offline CLI, immutable report publication.
def main(argv=None):
    import argparse,json
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('snapshot','policy','bundles','costs','now','out'):p.add_argument('--'+k,required=True)
    p.add_argument('--discount',default='0');p.add_argument('--sell-percent',default='100');p.add_argument('--days',type=int,default=30);p.add_argument('--min-sales',type=int,default=3)
    a=p.parse_args(argv);load=lambda path:json.loads(read_input(path))
    result=search(load(a.snapshot),load(a.policy),load(a.bundles),a.now,load(a.costs),discount=a.discount,sell_percent=a.sell_percent,days=a.days,min_sales=a.min_sales)
    write_new(a.out,result);print(a.out)
if __name__=='__main__':main()
