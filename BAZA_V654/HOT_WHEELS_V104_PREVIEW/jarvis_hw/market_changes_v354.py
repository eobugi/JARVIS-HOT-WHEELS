"""Offline fixed-price valuation and comparable-page changes. Never fetches or sends."""
import argparse, re
from decimal import Decimal
from . import ebay_browse_v128 as browse, fresh_valuation_v319 as fresh
from .auction_watch_v119 import snapshot,timestamp,cents,normalize
from .browse_envelope_v250 import validate_page
from .browse_transport_v251 import decode_response
from .business_flow_v344 import load_local
from .sold_evidence_v59 import validate_lot
from .opportunity_alert_v334 import validate_policy,SOUNDS
from .transfer import encoded,write_new
from .workflow import digest,read_input
from app.profit import Costs,dec,count

# V350: keep pure FIXED_PRICE rows separate; mixed auction options remain auctions.
def intake(raw,captured_at,now,source,scope,*,accept_best_offer=False):
    if type(accept_best_offer) is not bool:raise ValueError("Explicit best offer flag required")
    if not isinstance(scope,str) or not 1<=len(scope)<=300 or not scope.strip():raise ValueError('Explicit comparable search scope required')
    if not isinstance(raw,bytes) or not 0<len(raw)<=4*1024*1024:raise ValueError('Raw response limit')
    if not 0<=(timestamp(now)-timestamp(captured_at)).total_seconds()<=120:raise ValueError('Stale/future capture')
    data=decode_response(raw);items=validate_page(data);parsed=browse.parse(data);rows=parsed['rows'];seen={x['id'] for x in rows}
    for x in items:
        if not isinstance(x,dict):continue
        options=x.get('buyingOptions')
        if options!=['FIXED_PRICE'] and not (accept_best_offer and isinstance(options,list) and len(options)==2 and all(isinstance(o,str) for o in options) and set(options)=={'FIXED_PRICE','BEST_OFFER'}):continue
        m=re.fullmatch(r'v1\|([0-9]{9,15})\|0',x.get('itemId','') if isinstance(x.get('itemId'),str) else '')
        title=x.get('title')
        if not m or not isinstance(title,str) or not 1<=len(title)<=500:continue
        k=m[1]
        if k in seen:raise ValueError('Duplicate listing')
        seen.add(k);opts=x.get('shippingOptions');shipping=browse.money(opts[0].get('shippingCost')) if isinstance(opts,list) and len(opts)==1 and isinstance(opts[0],dict) else None
        # An absent end date is not a deadline. Fixed offers are never marked urgent.
        rows.append(dict(id=k,url='https://www.ebay.de/itm/'+k,title=title,format='fixed',status='unknown',currency='EUR',bid_cents=browse.money(x.get('price')),shipping_cents=shipping,declared_quantity=None,ends_at=None))
    snap=dict(schema='jarvis-auction-snapshot-v119',captured_at=captured_at,source=source,rows=rows);snapshot(snap)
    return dict(schema='jarvis-market-capture-v350',snapshot=snap,scope=scope,raw_sha256=digest(raw),has_next=parsed['has_next'],skipped=len(items)-len(rows),source_authenticated=False)

def check_capture(c):
    if not isinstance(c,dict) or set(c)!={'schema','snapshot','scope','raw_sha256','has_next','skipped','source_authenticated'} or c['schema']!='jarvis-market-capture-v350' or c['source_authenticated'] is not False or not isinstance(c['scope'],str) or not c['scope'].strip() or not re.fullmatch('[a-f0-9]{64}',c['raw_sha256']) or type(c['has_next']) is not bool or type(c['skipped']) is not int or c['skipped']<0:raise ValueError('Invalid capture')
    return snapshot(c['snapshot'])

def total(r):
    return r['bid_cents']+r['shipping_cents'] if r['bid_cents'] is not None and r['shipping_cents'] is not None else None

# V351: fixed single/lot valuation only after explicit human review tied to the exact capture.
def rank_fixed(c,reviews,now,costs,max_total_cents,*,discount='0',days=30,min_sales=3):
    cap=check_capture(c);t=timestamp(now)
    if not 0<=(t-cap).total_seconds()<=120 or not cents(max_total_cents):raise ValueError('Fresh capture and budget required')
    if set(costs)!={'other','fee_percent','fee_fixed_per_order','packing_per_order','outbound_per_order','target_profit'}:raise ValueError('Explicit costs required')
    Costs(purchase='0',inbound='0',**costs);count(days)
    if dec(discount)>100 or type(min_sales) is not int or not 2<=min_sales<=100:raise ValueError('Invalid valuation policy')
    if not isinstance(reviews,dict) or not set(reviews)<={r['id'] for r in c['snapshot']['rows'] if r['format']=='fixed'}:raise ValueError('Unbound fixed reviews')
    ranked=[];review=[];excluded=[]
    for r in c['snapshot']['rows']:
        if r['format']!='fixed':continue
        d=dict(id=r['id'],title=r['title'],url=r['url'],current_total_cents=total(r),valuation=None)
        if r['status']=='ended' or total(r) is None or total(r)>max_total_cents:excluded.append(dict(d,state='unavailable_or_cost_unknown_or_over_budget'));continue
        if r['id'] not in reviews:review.append(dict(d,state='needs_listing_review'));continue
        try:
            e=reviews[r['id']]
            if set(e)!={'capture_sha256','listing_id','confirmed_active','lot_confirmed','lot','packets'} or e['capture_sha256']!=digest(encoded(c)) or e['listing_id']!=r['id'] or e['confirmed_active'] is not True or e['lot_confirmed'] is not True:raise ValueError('Explicit exact capture review required')
            lot=e['lot'];validate_lot(lot)
            if r['declared_quantity'] is not None and r['declared_quantity']!=lot['declared_quantity']:raise ValueError('Quantity mismatch')
            scenario=dict(name='fixed_conservative',basis='low',sell_percent='100',discount_percent=discount,days=days)
            calc=fresh.plan(lot,e['packets'],t.date().isoformat(),dict(costs,purchase=str(Decimal(r['bid_cents'])/100),inbound=str(Decimal(r['shipping_cents'])/100)),[scenario],min_sales=min_sales,purchase_id=r['id'])
            if any(x['listing_id']==r['id'] for x in calc['coverage']['excluded']):raise ValueError('Purchase cannot be sold evidence')
            s=calc['scenarios'][0];cov=calc['coverage'];d['valuation']=dict(quantity=cov['declared'],priced=cov['priced'],coverage=cov,forecast=s['forecast'] if s['assumed_sold'] else None,maximum_price_eur=str(min(Decimal(s['partial_scenario_ceiling_eur']),Decimal(max_total_cents-r['shipping_cents'])/100).quantize(Decimal('.01'))) if s['partial_scenario_ceiling_eur'] is not None else None)
        except (ValueError,TypeError,KeyError,AttributeError,ArithmeticError,IndexError):review.append(dict(d,state='invalid_or_changed_evidence'));continue
        if not s['assumed_sold']:review.append(dict(d,state='needs_sold_comparisons'));continue
        if s['partial_scenario_ceiling_eur'] is None or Decimal(r['bid_cents'])/100>Decimal(s['partial_scenario_ceiling_eur']):excluded.append(dict(d,state='below_profit_target'));continue
        ranked.append(dict(d,state='candidate_for_manual_review',partial=cov['priced']!=cov['declared']))
    ranked.sort(key=lambda d:(d['partial'],-Decimal(d['valuation']['forecast']['profit_before_tax_eur']),d['id']))
    return dict(schema='jarvis-fixed-ranking-v351',capture_sha256=digest(encoded(c)),as_of=now,ranked=ranked,review_queue=review,excluded=excluded,source_verified=False,purchase_approved=False,live_network=False)

# V352: only consecutive comparable observed pages, not proof of listing publication or sale.
def changes(current,previous=None,*,min_drop_cents=1):
    at=check_capture(current)
    if not cents(min_drop_cents) or not min_drop_cents:raise ValueError('Positive drop threshold required')
    rows=current['snapshot']['rows'];prior={}
    if previous is not None:
        if check_capture(previous)>=at or current['scope']!=previous['scope'] or current['snapshot']['source']!=previous['snapshot']['source']:raise ValueError('Incomparable captures')
        prior={r['id']:r for r in previous['snapshot']['rows']}
    events=[]
    for r in rows:
        old=prior.get(r['id']);newtotal=total(r);oldtotal=total(old) if old else None
        changed=[k for k in r if old is not None and old[k]!=r[k]]
        stable=old is not None and all(r[k]==old[k] for k in ('title','format','declared_quantity','currency','url')) and old['status']!='ended' and r['status']!='ended'
        drop=oldtotal-newtotal if stable and oldtotal is not None and newtotal is not None else None
        event='baseline' if previous is None else 'newly_seen' if old is None else 'changed' if changed else 'unchanged'
        if drop is not None and drop>=min_drop_cents:event='total_price_drop'
        events.append(dict(id=r['id'],event=event,changed_fields=changed,previous_total_cents=oldtotal,current_total_cents=newtotal,drop_cents=drop if drop is not None and drop>0 else None))
    return dict(schema='jarvis-market-changes-v352',capture_sha256=digest(encoded(current)),previous_sha256=digest(encoded(previous)) if previous is not None else None,events=events,missing_from_page=sorted(set(prior)-{r['id'] for r in rows}),publication_time_verified=False,missing_means_sold=False)

# V353: only propose alerts for freshly recomputed, reviewed fixed opportunities and actual observed changes.
def run(current,previous,reviews,now,costs,max_total_cents,alarm_policy,*,min_drop_cents=1,apply_cycle_limit=True):
    if type(apply_cycle_limit) is not bool:raise ValueError('Explicit limit flag required')
    p=validate_policy(alarm_policy);diff=changes(current,previous,min_drop_cents=min_drop_cents);rank=rank_fixed(current,reviews,now,costs,max_total_cents)
    events={x['id']:x for x in diff['events']};intents=[]
    for d in rank['ranked']:
        event=events[d['id']]
        if event['event'] not in ('newly_seen','total_price_drop'):continue
        v=d['valuation'];profit=Decimal(v['forecast']['profit_before_tax_eur'])*100
        if profit<p['min_profit_cents']:continue
        category='exceptional' if not d['partial'] and profit>=p['exceptional_profit_cents'] else 'interesting'
        intents.append(dict(id=d['id'],url=d['url'],title=d['title'],event=event['event'],drop_cents=event['drop_cents'],category=category,sound=SOUNDS[category],profit_before_tax_eur=v['forecast']['profit_before_tax_eur'],current_total_cents=d['current_total_cents'],delivery_status='not_sent',review_required=True))
    if apply_cycle_limit:intents=intents[:p['max_per_cycle']]
    return dict(schema='jarvis-market-run-v354',changes=diff,fixed_ranking=rank,intents=intents,delivery_deduplication_applied=False,notifications_sent=False,automatic_purchase=False,live_network=False)

# V354: standalone local CLI, never overwrites a report.
def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='cmd',required=True)
    a=sub.add_parser('intake')
    for k in ('raw','captured-at','now','source','scope','out'):a.add_argument('--'+k,required=True)
    a=sub.add_parser('run')
    for k in ('current','reviews','now','costs','alarm-policy','out'):a.add_argument('--'+k,required=True)
    a.add_argument('--previous');a.add_argument('--max-total-cents',required=True,type=int);a.add_argument('--min-drop-cents',default=1,type=int)
    a=p.parse_args(argv)
    if a.cmd=='intake':r=intake(read_input(a.raw),a.captured_at,a.now,a.source,a.scope)
    else:r=run(load_local(a.current),load_local(a.previous) if a.previous else None,load_local(a.reviews),a.now,load_local(a.costs),a.max_total_cents,load_local(a.alarm_policy),min_drop_cents=a.min_drop_cents)
    write_new(a.out,r)
if __name__=='__main__':main()
