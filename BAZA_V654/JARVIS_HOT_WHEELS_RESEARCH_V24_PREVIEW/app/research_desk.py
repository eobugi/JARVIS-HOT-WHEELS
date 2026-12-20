"""EBAY55: one research page per SKU, coverage and all alternate queries."""
from .research_workbench import queries
from .search import iso
from .market_match import screen

def desk(catalog,comps,sku,as_of):
    iso(as_of);car=catalog.get(sku)
    # Stored variant may include the series ordinal, e.g. '9/10 KW'. Keep it
    # separately from sponsor queries to reproduce the actual Acura search.
    import re
    markings=re.sub(r'^\s*\d+/\d+\s*','',car.variant).strip()
    if car.series.casefold().find('boulevard')>=0:markings=re.sub(r'^\d+\s+','',markings)
    strategies=queries(car.casting or car.name,car.series,car.color,markings,car.product_code,car.year)
    summary=None
    if car.confidence=='confirmed':summary=comps.summarize(sku,as_of,90)
    return dict(car=car,strategies=strategies,summary=summary,confirmed=car.confidence=='confirmed',price_ready=summary is not None and summary['sold']['count']>=3)
