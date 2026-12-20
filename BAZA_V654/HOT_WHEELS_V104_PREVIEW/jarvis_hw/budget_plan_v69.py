"""Explicit selection and cash reservation, without automatic purchase or reinvestment."""
from decimal import Decimal
from .collection_compare_v68 import compare
from .sold_evidence_v59 import money,canonical_item,verify
from .workflow import digest
from .transfer import encoded

def plan(sessions,selections,budget,reservations):
    c=compare(sessions);by={s['listing_id']:s for s in sessions};budget=money(budget)
    if not isinstance(selections,list) or not 1<=len(selections)<=len(by) or not isinstance(reservations,list):raise ValueError('Explicit selections and reservations required')
    reserved={}
    for r in reservations:
        if set(r)!={'url','amount_eur'}:raise ValueError('Invalid reservation')
        _,key=canonical_item(r['url'])
        if key in reserved:raise ValueError('Repeated reservation')
        reserved[key]=money(r['amount_eur'])
    selected=set();rows=[];capital=Decimal(0);profit=Decimal(0);economic=Decimal(0);horizons=set()
    for x in selections:
        if set(x)!={'listing_id','transport','scenario'} or x['listing_id'] not in by or x['listing_id'] in selected or x['listing_id'] in reserved:raise ValueError('Repeated or unknown selection/reservation')
        key=x['listing_id'];selected.add(key);s=by[key];i=s['inputs'];r=s['report']
        opts=[t for t in r['transport']['options'] if t['assumptions']['name']==x['transport']];results=[t for t in r['results'] if t['name']==x['transport']]
        if len(opts)!=1 or len(results)!=1:raise ValueError('Unknown transport')
        sc=[a for a in results[0]['scenarios'] if a['assumptions']['name']==x['scenario']]
        if len(sc)!=1:raise ValueError('Unknown scenario')
        sc=sc[0];f=sc['forecast'];horizons.add(sc['assumptions']['days'])
        # Reserve acquisition + modeled future fulfillment and fees, no expected resale cash credit.
        acquisition=money(i['costs']['purchase'])+money(i['costs']['other'])+money(opts[0]['cash_eur'])
        full=money(f['purchase_eur'])+money(f['other_costs_eur'])+money(f['fee_eur'])
        capital+=full;profit+=Decimal(f['profit_before_tax_eur']);economic+=Decimal(sc['economic_profit_after_time_eur'])
        rows.append(dict(**x,acquisition_eur=str(acquisition),modeled_total_cash_eur=str(full),profit_before_tax_eur=f['profit_before_tax_eur'],days=sc['assumptions']['days'],unpriced=r['gaps']['coverage']['unpriced'],seller_checks_open=[k for k,v in i['seller_checks'].items() if not v]))
    if len(horizons)!=1:raise ValueError('Select scenarios with equal forecast horizons')
    overlap=selected|set(reserved)
    if any(len(overlap&set(p['listing_ids']))>1 for p in c['shared_photos']):raise ValueError('Shared photo, potential double purchase')
    if any(selected&set(p['listing_ids']) for p in c['conflicting_sales']):raise ValueError('Conflicting comparable evidence')
    # Reservations may refer to a listing without a session in the comparison.
    for key in selected:
        inputs=by[key]['inputs']
        if any(row['listing_id'] in reserved for p in inputs['packets'] for row in verify(inputs['lot'],p)):
            raise ValueError('Reserved purchase listing cannot serve as sold evidence')
    reserved_total=sum(reserved.values(),Decimal('0.00'));remaining=budget-reserved_total-capital
    return dict(schema='jarvis-budget-plan-v69',comparison_sha256=digest(encoded(c)),rows=rows,budget_eur=str(budget),prior_reserved_eur=str(reserved_total),reservations_without_session=sorted(set(reserved)-set(by)),modeled_cash_required_eur=str(capital),remaining_eur=str(remaining),within_modeled_budget=remaining>=0,forecast_profit_eur=str(profit),economic_profit_eur=str(economic),days=horizons.pop(),purchase_approved=False,source_verified=False)
