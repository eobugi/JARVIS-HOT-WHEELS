"""Read and replay isolated V86 sources, reject overlapping records before aggregation."""
import json
from pathlib import Path
from collections import defaultdict
from . import operations_v86 as ops
from .stock_verify_v72 import verify, blob
from .listing_register_v77 import fields, identifier
from .transfer import encoded
from .workflow import digest
from app.search import iso


def load(sources):
    if not isinstance(sources,list) or not 1<=len(sources)<=50:
        raise ValueError('Select 1 to 50 isolated collections')
    loaded=[];seen=set();paths=set()
    for spec in sources:
        fields(spec,'id receipt batch operations'); key=identifier(spec['id'])
        if key in seen:raise ValueError('Duplicate collection label')
        seen.add(key)
        dirs=[]
        for k in ('receipt','batch','operations'):
            p=Path(spec[k]);
            if p.is_symlink() or not p.is_dir():raise ValueError('Invalid source directory')
            dirs.append(p.resolve())
        if len(set(dirs))!=3 or paths.intersection(dirs):raise ValueError('Source directory reused')
        paths.update(dirs)
        receipt,batch,folder=dirs
        ledger,report=ops.verify_export(receipt,batch,folder)
        stock=verify(receipt)
        review=json.loads(blob(batch,'review.json'))
        photos={x['photo'] for x in stock['session']['inputs']['lot']['source_evidence']}
        photos.update(p['sha256'] for r in review['rows'] for p in r['photos'])
        photos.update(p['sha256'] for e in ledger['events'] if e['type']=='relist_review' for p in e['photos'])
        loaded.append(dict(id=key,lot_id=stock['receipt']['lot_id'],purchase_listing_id=stock['receipt']['listing_id'],receipt_sha256=digest(encoded(stock['manifest'])),photos=sorted(photos),report=report,ledger=ledger))
    loaded.sort(key=lambda s:s['id'])
    validate(loaded)
    return loaded


def validate(sources):
    if not sources:raise ValueError('Empty portfolio')
    dates={s['report']['as_of'] for s in sources}
    if len(dates)!=1:raise ValueError('All collections need the same report date')
    iso(next(iter(dates)))
    ids=defaultdict(set)
    for s in sources:
        r=s['report'];key=s['id']
        for kind,values in [('collection',[key]),('lot',[s['lot_id']]),('purchase_listing',[s['purchase_listing_id']]),('receipt',[s['receipt_sha256']]),('photo',s['photos']),('sku',[x['sku'] for x in r['inventory']]),('listing',[x['listing_id'] for x in r['listings']]),('order',[x['order_id'] for x in r['orders']]),('sale_line',[x['line_id'] for x in r['sales']]),('package',[x['package_id'] for x in r['packages']])]:
            for value in values:ids[(kind,value)].add(key)
    conflicts=sorted((kind,value,sorted(keys)) for (kind,value),keys in ids.items() if len(keys)>1)
    if conflicts:raise ValueError('Cross-collection collisions: '+json.dumps(conflicts,ensure_ascii=False))
    if len({s['id'] for s in sources})!=len(sources):raise ValueError('Duplicate collection label')
    return next(iter(dates))


def binding(sources):
    return digest(encoded([dict(id=s['id'],receipt_sha256=s['receipt_sha256'],report_sha256=digest(encoded(s['report']))) for s in sorted(sources,key=lambda x:x['id'])]))
