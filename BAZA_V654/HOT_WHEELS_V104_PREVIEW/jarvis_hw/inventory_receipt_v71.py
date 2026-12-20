"""Physically checked purchase receipt -> new isolated V24 stock database; no production merge."""
from dataclasses import replace
from pathlib import Path
from .lot_session_v67 import validate
from .sold_evidence_v59 import validate_lot,iso,money
from .workflow import digest
from .transfer import encoded,write_new
from app.catalog import Catalog
from app.stock import Stock

FIELDS={'session_sha256','purchased_on','received_on','as_of','actual_purchase_eur','actual_inbound_eur','actual_other_eur','receipt_note','confirmed_skus','physical_count','physical_reviewed','purchase_confirmed'}

def prepare(session,receipt):
    validate(session);i=session['inputs'];cars=validate_lot(i['lot'])
    if not isinstance(receipt,dict) or set(receipt)!=FIELDS or receipt['session_sha256']!=digest(encoded(session)):raise ValueError('Receipt does not bind to session')
    if receipt['physical_reviewed'] is not True or receipt['purchase_confirmed'] is not True:raise ValueError('Physical receipt and completed purchase must be explicitly confirmed')
    if not iso(i['offer']['observed_on'])<=iso(receipt['purchased_on'])<=iso(receipt['received_on'])<=iso(receipt['as_of']):raise ValueError('Invalid receipt dates')
    if not isinstance(receipt['receipt_note'],str) or not receipt['receipt_note'].strip() or len(receipt['receipt_note'])>1000:raise ValueError('Receipt evidence required')
    ids=receipt['confirmed_skus'];count=receipt['physical_count']
    if not isinstance(ids,list) or any(not isinstance(x,str) for x in ids) or len(ids)!=len(set(ids)) or set(ids)!={c.sku for c in cars}:raise ValueError('Every physically received SKU must match the reviewed sheet')
    if type(count) is not int or count<=0 or count!=len(cars) or count!=i['lot']['declared_quantity'] or any(r['status']=='pending' for r in i['lot']['rows']):raise ValueError('Unresolved count or identity; correct sheet first')
    total=sum(money(receipt[k]) for k in ('actual_purchase_eur','actual_inbound_eur','actual_other_eur'))
    return dict(schema='jarvis-receipt-v71',listing_id=session['listing_id'],lot_id='EBAY-'+session['listing_id'],receipt=receipt,total_eur=str(total),sku_map={c.sku:'EBAY-'+session['listing_id']+'-'+c.sku for c in cars},physical_review_declared=True,source_verified=False,production_imported=False)

def export(session,receipt,out,*,confirmed=False):
    if confirmed is not True:raise ValueError('Explicit isolated stock export required')
    p=prepare(session,receipt);out=Path(out);out.mkdir(mode=0o700)
    write_new(out/'receipt.json',p)
    write_new(out/'session.json',session)
    cat=Catalog(out/'stock.sqlite3')
    try:
        cars=[replace(c,sku=p['sku_map'][c.sku]) for c in validate_lot(session['inputs']['lot'])];cat.add_many(cars);stock=Stock(cat)
        rows=stock.receive(p['lot_id'],session['canonical_url'],receipt['purchased_on'],receipt['actual_purchase_eur'],receipt['actual_inbound_eur'],receipt['actual_other_eur'],list(p['sku_map'].values()))
        if len(rows)!=receipt['physical_count'] or sum(money(r['cost_eur']) for r in rows)!=money(p['total_eur']):raise ValueError('Stock readback mismatch')
        if cat.db.execute('PRAGMA integrity_check').fetchone()!=('ok',):raise ValueError('SQLite integrity check failed')
    finally:cat.close()
    write_new(out/'stock_readback.json',rows)
    manifest={k:digest((out/k).read_bytes()) for k in ('receipt.json','session.json','stock.sqlite3','stock_readback.json')}
    write_new(out/'manifest.json',manifest)
    return dict(receipt=p,stock=rows,manifest=manifest,production_imported=False)
