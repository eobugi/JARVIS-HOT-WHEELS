"""EBAY59: collection-scale research priority, exact variants only share evidence."""
from .search import iso
from .research_desk import desk

def queue(catalog,comps,skus,as_of):
    iso(as_of)
    if not 1<=len(skus)<=1000 or len(skus)!=len(set(skus)):raise ValueError('1 do 1000 unikalnych SKU')
    groups={}
    for sku in skus:
        c=catalog.get(sku);key=('confirmed',c.match_key()) if c.confidence=='confirmed' else ('unconfirmed',sku)
        groups.setdefault(key,[]).append(c)
    rows=[]
    for (state,_),cars in groups.items():
        c=cars[0];r=desk(catalog,comps,c.sku,as_of);s=r['summary'];sold=s['sold']['count'] if s else None
        rows.append(dict(sku=c.sku,name=c.name,skus=[x.sku for x in cars],quantity=len(cars),confirmed=r['confirmed'],sold=sold,active=s['active']['count'] if s else None,missing=max(0,3-sold) if sold is not None else None,ready=r['price_ready'],query=r['strategies'][0]))
    return sorted(rows,key=lambda x:(x['ready'],not x['confirmed'],-x['quantity'],x['sold'] if x['sold'] is not None else -1,x['sku']))
