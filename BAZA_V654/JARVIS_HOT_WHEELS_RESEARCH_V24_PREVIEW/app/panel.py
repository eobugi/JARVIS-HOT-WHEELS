"""EBAY05: rank lots by conservative forecast; incomplete lots never ranked."""
from dataclasses import replace
from .profit import scenarios,money,count
from .search import iso

def assess(lot,catalog,comparisons,costs,as_of,days,min_sold=3,max_age=90,synthetic=False,buyer_shipping='0'):
    count(min_sold); count(days); end=iso(as_of); ship=money(buyer_shipping)
    if iso(lot.observed_on)>end: raise ValueError('Oferta z przyszłości')
    low=[]; high=[]; missing=[]; detail=[]; known=0
    for sku,n in lot.items.items():
        try: s=comparisons.summarize(sku,as_of,max_age,synthetic)
        except ValueError as e: missing.append(f'{sku}: {e}'); continue
        sold=s['sold']; detail.append({'sku':sku,'quantity':n,'sold_count':sold['count'],'active_count':s['active']['count'],'sold_records':sold['records']})
        if sold['count']<min_sold: missing.append(f'{sku}: za mało potwierdzonych sprzedaży ({sold["count"]}/{min_sold})'); continue
        known+=n; low.extend([sold['min_item_eur']+ship]*n); high.extend([sold['max_item_eur']+ship]*n)
    if sum(lot.items.values())<lot.quantity: missing.append('Nie wszystkie sztuki zidentyfikowane')
    if (end-iso(lot.observed_on)).days>max_age: missing.append('Cena kolekcji nieaktualna według przyjętego okna')
    outcome={'lot_id':lot.lot_id,'url':lot.url,'quantity':lot.quantity,'priced_quantity':known,'missing':missing,'details':detail,'synthetic':synthetic,'assumptions':{'min_sold':min_sold,'max_age_days':max_age,'days':days,'buyer_shipping_per_order_eur':ship,'one_order_per_car':True,'all_units_sell_within_horizon_assumed_not_predicted':True,'low_high':'observed min/max item prices, not probabilities','automatic_purchase':False},'forecast':None,'status':'INSUFFICIENT_DATA'}
    if missing: return outcome
    c=replace(costs,purchase=lot.purchase,inbound=lot.inbound)
    outcome['forecast']=scenarios(c,low,high,days); outcome['status']='REVIEW_REQUIRED'; return outcome

def rank(results):
    good=[r for r in results if r['forecast'] is not None]; bad=[r for r in results if r['forecast'] is None]
    if len({r['lot_id'] for r in results})!=len(results): raise ValueError('Powtórzone ID kolekcji')
    if len({r['synthetic'] for r in results})>1: raise ValueError('Nie mieszaj demo i prawdziwych danych')
    if len({repr(r['assumptions']) for r in results})>1: raise ValueError('Porównuj te same założenia')
    return {'ranked':sorted(good,key=lambda r:r['forecast']['conservative']['profit_before_tax_eur'],reverse=True),'unranked':bad}
