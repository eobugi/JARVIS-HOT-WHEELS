"""Batch draft preparation, atomic local-only save; no eBay upload."""
import json
from .drafts import make_draft
from .bulk import selected

def prepare(stock,rows):
    if not rows or len(rows)>500 or len({r['sku'] for r in rows})!=len(rows): raise ValueError('Wybierz unikalne SKU (maks. 500)')
    drafts=[make_draft(stock.catalog.get(r['sku']),r['price'],r['price_source'],r['condition_note_de'],r['reviewed']) for r in rows]
    with stock.db:
        stock.db.execute('BEGIN IMMEDIATE')
        for d in drafts:
            if stock.db.execute("UPDATE units SET status='draft' WHERE sku=? AND status IN ('stock','draft')",(d['sku'],)).rowcount!=1: raise ValueError('Niedostępna sztuka: '+d['sku'])
            stock.db.execute('INSERT INTO drafts VALUES (?,?) ON CONFLICT(sku) DO UPDATE SET payload=excluded.payload',(d['sku'],json.dumps(d,ensure_ascii=False)))
    return drafts

def review_bytes(stock,skus):
    return json.dumps({'kind':'LOCAL_REVIEW_NOT_UPLOAD','publish_permitted':False,'drafts':selected(stock,skus)},ensure_ascii=False,indent=2).encode()
