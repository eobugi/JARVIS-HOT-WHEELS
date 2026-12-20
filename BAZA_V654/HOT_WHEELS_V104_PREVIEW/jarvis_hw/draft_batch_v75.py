"""Create reviewed German offline drafts using the actual V24 Stock.draft API."""
import json
from pathlib import Path
from dataclasses import replace,asdict
from .stock_verify_v72 import verify,expected,blob,verified_files,compare_db,no_sidecars
from .sku_pricing_v74 import validate_packet
from .workflow import digest
from .transfer import encoded,write_new
from app.catalog import Catalog
from app.stock import Stock

BASE=('stock.sqlite3','drafts.json','review.json','pricing.json','receipt_binding.json')
def photo_names(review,pricing):
    wanted={r['sku'] for r in pricing['rows']};out={}
    for i,r in enumerate(review['rows'],1):
        if r['sku'] in wanted:
            out[r['sku']]=[(f'photo_{i:04d}_{j:02d}{Path(e["path"]).suffix.lower()}',e) for j,e in enumerate(r['photos'],1)]
    return out

def populate(cat,stock,review,pricing,folder,names):
    expected(stock['session'],stock['receipt']['receipt'],cat)
    store=Stock(cat);by_sku={r['sku']:r for r in review['rows']};drafts=[]
    for r in pricing['rows']:
        sku=r['sku'];car=cat.get(sku)
        car=replace(car,photos=tuple(str((folder/n).resolve()) for n,e in names[sku]))
        with cat.db:
            cat.db.execute('UPDATE cars SET payload=? WHERE sku=?',(json.dumps(asdict(car),ensure_ascii=False),sku))
        draft=store.draft(sku,r['price_eur'],r['price_source'],by_sku[sku]['note_de'],True)
        drafts.append(draft)
    return dict(schema='jarvis-drafts-v75',rows=drafts,stock=store.all(),unpriced_or_unreviewed=sorted(set(r['sku'] for r in stock['stock'])-set(by_sku for by_sku in names)),production_imported=False,publish_permitted=False)

def export(root,review,pricing,out,*,confirmed=False):
    if confirmed is not True:raise ValueError('Explicit local draft creation required')
    stock=verify(root);validate_packet(root,review,pricing)
    if not pricing['rows']:raise ValueError('No reviewed prices')
    names=photo_names(review,pricing);folder=Path(out).resolve();folder.mkdir(mode=0o700)
    for entries in names.values():
        for n,e in entries:
            p=Path(e['path']);data=blob(p.parent,p.name,50*1024*1024)
            if digest(data)!=e['sha256']:raise ValueError('Photo changed')
            with (folder/n).open('xb') as f:f.write(data)
    cat=Catalog(folder/'stock.sqlite3')
    try:
        result=populate(cat,stock,review,pricing,folder,names)
        if cat.db.execute('PRAGMA integrity_check').fetchall()!=[('ok',)]:raise ValueError('Draft DB integrity failure')
    finally:cat.close()
    for n,obj in [('drafts.json',result),('review.json',review),('pricing.json',pricing),('receipt_binding.json',stock['manifest'])]:write_new(folder/n,obj)
    manifest={n:digest(blob(folder,n)) for n in (*BASE,*(n for entries in names.values() for n,e in entries))}
    write_new(folder/'manifest.json',manifest)
    return result

def verify_batch(root,folder):
    stock=verify(root);folder=Path(folder).resolve();no_sidecars(folder)
    review=json.loads(blob(folder,'review.json'));pricing=json.loads(blob(folder,'pricing.json'));validate_packet(root,review,pricing)
    names=photo_names(review,pricing)
    data,manifest=verified_files(folder,(*BASE,*(n for entries in names.values() for n,e in entries)))
    if json.loads(data['receipt_binding.json'])!=stock['manifest']:raise ValueError('Wrong receipt')
    for entries in names.values():
        for n,e in entries:
            if digest(data[n])!=e['sha256']:raise ValueError('Copied photo mismatch')
    cat=Catalog(':memory:')
    try:
        result=populate(cat,stock,review,pricing,folder,names)
        if result!=json.loads(data['drafts.json']):raise ValueError('Draft replay mismatch')
        compare_db(data['stock.sqlite3'],cat.db)
    finally:cat.close()
    return result,pricing,names,data,manifest
