"""EBAY36: group confirmed live inventory by exact identity, prioritize missing sold evidence."""
from .search import ebay_url, iso

def rows(stock, comps, as_of, days=90, synthetic=False):
    iso(as_of)
    if type(days) is not int or not 1<=days<=3650: raise ValueError('Zakres dni 1 do 3650')
    groups={}
    active={u['sku'] for u in stock.all() if u['status']!='sold'}
    for c in stock.catalog.all():
        if c.sku in active and c.confidence=='confirmed':groups.setdefault(c.match_key(),[]).append(c)
    out=[]
    for group in groups.values():
        c=group[0]; summary=comps.summarize(c.sku,as_of,days,synthetic)
        q=' '.join(filter(None,[c.manufacturer,c.casting,c.product_code,c.year,c.variant,c.color]))
        out.append(dict(sku=c.sku,skus=[x.sku for x in group],name=c.name,query=q,package_condition=c.package_condition,car_condition=c.car_condition,active=summary['active']['count'],sold=summary['sold']['count'],median_sold=summary['sold']['median_item_eur'],active_url=ebay_url(q),sold_url=ebay_url(q,True)))
    return sorted(out,key=lambda r:(r['sold']>=3,-len(r['skus']),r['sold'],r['sku']))
