"""Offline discovery and conservative ranking of single-car German auctions. No network or alerts."""
from decimal import Decimal
from .auction_watch_v119 import snapshot,timestamp,normalize,cents
from .fresh_valuation_v319 import auction_estimate
from .auction_lot_link_v153 import verify as verify_link
from .sold_evidence_v59 import validate_lot
from .workflow import digest,read_input
from .transfer import encoded,write_new
from app.profit import Costs,money,dec,count

# V320: configurable local text discovery, including explicit spelling aliases.
def discover(current,policy,now):
    captured=snapshot(current);now_dt=timestamp(now)
    if not isinstance(policy,dict) or set(policy)!={'brand_aliases','phrases','max_total_cents','min_remaining_seconds','max_remaining_seconds','max_snapshot_age_seconds'}:raise ValueError('Explicit discovery policy required')
    for key in ('brand_aliases','phrases'):
        terms=policy[key]
        if not isinstance(terms,list) or not 1<=len(terms)<=30 or any(not isinstance(t,str) or len(t)>100 or not normalize(t) for t in terms):raise ValueError('Invalid search terms')
    if not cents(policy['max_total_cents']) or any(type(policy[k]) is not int or not 1<=policy[k]<=86400 for k in ('min_remaining_seconds','max_remaining_seconds','max_snapshot_age_seconds')) or policy['min_remaining_seconds']>policy['max_remaining_seconds']:raise ValueError('Invalid search limits')
    if not 0<=(now_dt-captured).total_seconds()<=min(120,policy['max_snapshot_age_seconds']):raise ValueError('Stale/future snapshot')
    out=[]
    for row in current['rows']:
        title=' '+normalize(row['title'])+' '
        aliases=[p for p in policy['brand_aliases'] if ' '+normalize(p)+' ' in title]
        terms=[p for p in policy['phrases'] if ' '+normalize(p)+' ' in title]
        remaining=int((timestamp(row['ends_at'])-now_dt).total_seconds()) if row['ends_at'] else None
        total=row['bid_cents']+row['shipping_cents'] if row['bid_cents'] is not None and row['shipping_cents'] is not None else None
        reasons=[]
        if not aliases or not terms:reasons.append('query_mismatch')
        if row['format']!='auction':reasons.append('unsupported_format')
        if row['status']=='ended' or remaining is None or not policy['min_remaining_seconds']<=remaining<=policy['max_remaining_seconds']:reasons.append('end_window_or_unknown')
        if total is None or total>policy['max_total_cents']:reasons.append('cost_over_limit_or_unknown')
        if row['declared_quantity'] not in (1,None):reasons.append('not_single_car')
        out.append(dict(id=row['id'],url=row['url'],title=row['title'],remaining_seconds=remaining,current_total_cents=total,matched_aliases=aliases,matched_terms=terms,reasons=reasons,discovered=not reasons))
    return out

# V321: bind exact current row, reviewed evidence and a single exact catalog identity.
def bind_single(row,captured_at,bundle,now):
    if not isinstance(bundle,dict) or set(bundle)!={'link','evidence','lot','packets'}:raise ValueError('Review bundle schema')
    link,ev,lot=bundle['link'],bundle['evidence'],bundle['lot']
    r=verify_link(link,ev,lot,now)
    if timestamp(ev['captured_at'])!=timestamp(captured_at):raise ValueError('Different capture')
    review=ev['review']
    if any(row[k]!=v for k,v in {'id':r['listing_id'],'title':review['title'],'bid_cents':r['bid_cents'],'shipping_cents':r['shipping_cents']}.items()) or timestamp(row['ends_at'])!=timestamp(review['ends_at']):raise ValueError('Snapshot and review mismatch')
    if row['status']=='ended' or row['declared_quantity'] not in (None,1) or r['quantity']!=1 or len(validate_lot(lot))!=1:raise ValueError('Single reviewed identity required')
    return r

# V322: low observed price, explicit discount and costs; never use asking prices as sale evidence.
def price_single(row,captured_at,bundle,now,costs,discount,days,min_sales,max_total_cents):
    bind_single(row,captured_at,bundle,now)
    scenario=dict(name='conservative_single',basis='low',sell_percent='100',discount_percent=discount,days=days)
    est=auction_estimate(bundle['link'],bundle['evidence'],bundle['lot'],bundle['packets'],now,costs,[scenario],min_sales=min_sales)
    c=est['coverage']['rows'][0];s=est['scenarios'][0];forecast=s['forecast'];ceiling=s['partial_scenario_ceiling_eur']
    # Budget includes inbound shipping; valuation ceiling is for the bid alone.
    budget_ceiling=Decimal(max_total_cents-row['shipping_cents'])/100
    effective=min(Decimal(ceiling),budget_ceiling) if ceiling is not None else None
    eligible=forecast is not None and effective is not None and Decimal(row['bid_cents'])/100<=effective
    return dict(model=c['model'],identity=c['identity'],basis=c['basis'],samples=c['samples'],sales=c['selected_sales'],missing_sales=c['missing_sales'],observed_item_eur=c['observed_item_eur'],forecast=forecast,valuation_bid_ceiling_eur=ceiling,maximum_bid_eur=str(effective.quantize(Decimal('.01'))) if effective is not None else None,headroom_eur=str((effective-Decimal(row['bid_cents'])/100).quantize(Decimal('.01'))) if effective is not None else None,eligible=eligible,estimate_sha256=digest(encoded(est)))

# V323: distinguish actionable-for-review results from missing, conflicting or unprofitable evidence.
def search(current,policy,bundles,now,costs,*,discount='0',days=30,min_sales=3):
    discovery=discover(current,policy,now)
    if not isinstance(bundles,dict) or not set(bundles)<= {r['id'] for r in current['rows']}:raise ValueError('Unbound review bundle')
    if not isinstance(costs,dict) or set(costs)!={'other','fee_percent','fee_fixed_per_order','packing_per_order','outbound_per_order','target_profit'}:raise ValueError('Explicit cost assumptions required')
    Costs(purchase='0',inbound='0',**costs);count(days)
    if dec(discount)>100 or type(min_sales) is not int or not 2<=min_sales<=100:raise ValueError('Invalid valuation policy')
    rows={r['id']:r for r in current['rows']};ranked=[];review=[];excluded=[]
    for d in discovery:
        i=d['id'];d=dict(d,valuation=None)
        if not d['discovered']:excluded.append(dict(d,state='filtered'));continue
        if i not in bundles:review.append(dict(d,state='needs_listing_review'));continue
        try:v=price_single(rows[i],current['captured_at'],bundles[i],now,costs,discount,days,min_sales,policy['max_total_cents'])
        except (ValueError,TypeError,KeyError,AttributeError,ArithmeticError,IndexError):review.append(dict(d,state='invalid_or_changed_evidence'));continue
        d['valuation']=v
        if not v['forecast']:review.append(dict(d,state='needs_sold_comparisons'))
        elif not v['eligible']:excluded.append(dict(d,state='below_profit_or_budget_target'))
        else:ranked.append(dict(d,state='candidate_for_manual_review'))
    ranked.sort(key=lambda d:(-Decimal(d['valuation']['forecast']['profit_before_tax_eur']),0 if d['valuation']['basis']=='recent_7' else 1,d['remaining_seconds'],d['id']))
    review.sort(key=lambda d:(d['remaining_seconds'],d['id']))
    excluded.sort(key=lambda d:d['id'])
    for n,d in enumerate(ranked,1):d['rank']=n
    return dict(schema='jarvis-single-opportunities-v324',as_of=now,source=current['source'],snapshot_sha256=digest(encoded(current)),bundles_sha256=digest(encoded(bundles)),policy_sha256=digest(encoded(policy)),cost_assumptions=dict(costs),discount_percent=discount,days=days,min_sales=min_sales,ranked=ranked,review_queue=review,excluded=excluded,source_verified=False,prices_are_forecasts=True,purchase_approved=False,automatic_bid=False,notifications_sent=False,live_network=False)

# V324: explicit local CLI; never overwrite a report.
def main(argv=None):
    import argparse,json
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('snapshot','policy','bundles','costs','now','out'):p.add_argument('--'+k,required=True)
    p.add_argument('--discount',default='0');p.add_argument('--days',type=int,default=30);p.add_argument('--min-sales',type=int,default=3)
    a=p.parse_args(argv);load=lambda path:json.loads(read_input(path))
    result=search(load(a.snapshot),load(a.policy),load(a.bundles),a.now,load(a.costs),discount=a.discount,days=a.days,min_sales=a.min_sales)
    write_new(a.out,result);print(a.out)
if __name__=='__main__':main()
