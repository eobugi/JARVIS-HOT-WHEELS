"""EBAY60: German review previews with prices derived only from recent sold evidence."""
from .research_workbench import listing_previews
from .collection_research import queue
from .profit import money

def proposals(catalog,comps,skus,as_of):
    previews=listing_previews(catalog,skus);groups=queue(catalog,comps,skus,as_of);by={sku:g for g in groups for sku in g['skus']};summaries={}
    for row in previews:
        g=by[row['sku']];row.update(sold_count=g['sold'],price_basis=None,price_low=None,price_high=None,evidence_ids=[])
        if not g['ready']:continue
        if g['sku'] not in summaries:summaries[g['sku']]=comps.summarize(g['sku'],as_of,90)['sold']
        s=summaries[g['sku']];row.update(price=str(money(s['median_item_eur'])),price_low=str(money(s['min_item_eur'])),price_high=str(money(s['max_item_eur'])),price_basis='Mediana udokumentowanych sprzedaży, bez wysyłki, 90 dni',evidence_ids=[x['record_id'] for x in s['records']])
    return previews
