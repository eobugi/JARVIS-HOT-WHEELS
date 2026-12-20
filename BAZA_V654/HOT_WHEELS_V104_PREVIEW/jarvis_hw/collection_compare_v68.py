"""Compare distinct collection offers; shared photos block joint selection."""
from collections import defaultdict
from .lot_session_v67 import validate
from .sold_evidence_v59 import verify,money
from .workflow import digest
from .transfer import encoded

def compare(sessions):
    if not isinstance(sessions,list) or not 1<=len(sessions)<=50:raise ValueError('1 to 50 sessions required')
    keys=set();photos=defaultdict(set);sales=defaultdict(list);rows=[]; dates=set()
    for s in sessions:
        validate(s);i=s['inputs'];key=s['listing_id']; dates.add(i['as_of'])
        if key in keys:raise ValueError('Repeated purchase listing')
        keys.add(key)
        for p in i['lot']['source_evidence']:photos[p['photo']].add(key)
        for p in i['packets']:
            for r in verify(i['lot'],p):
                sales[r['listing_id']].append((key,(r['identity'],r['sold_date'],str(money(r['item_eur'])),str(money(r['shipping_eur'])))))
        c=s['report']['gaps']['coverage'];rows.append(dict(listing_id=key,title=i['offer']['title'],session_sha256=digest(encoded(s)),quantity=c['declared'],priced=c['priced'],unpriced=c['unpriced'],blockers=s['report']['blockers'],seller_checks_open=[k for k,v in i['seller_checks'].items() if not v],scenarios=s['report']['results']))
    if len(dates)!=1:raise ValueError('Compare offers on the same as-of date')
    shared=[dict(photo=p,listing_ids=sorted(k)) for p,k in sorted(photos.items()) if len(k)>1]
    conflicts=[];reused=[]
    for k,records in sorted(sales.items()):
        offers=sorted({x[0] for x in records})
        if len({x[1] for x in records})>1:
            conflicts.append(dict(sale_id=k,listing_ids=offers))
        elif len(offers)>1:
            reused.append(dict(sale_id=k,listing_ids=offers))
        if k in keys:conflicts.append(dict(sale_id=k,listing_ids=sorted(set(offers+[k]))))
    return dict(schema='jarvis-collection-compare-v68',as_of=dates.pop(),rows=rows,shared_photos=shared,conflicting_sales=conflicts,shared_comparables=reused,unique_comparable_ids=len(sales),comparable_count_basis="submitted IDs, including excluded or stale observations; not eligible sales",source_verified=False,purchase_approved=False)
