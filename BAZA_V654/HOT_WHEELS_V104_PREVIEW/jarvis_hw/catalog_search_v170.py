"""Filter verified historical snapshots without hiding global integrity errors."""
import unicodedata
from .analysis_history_v166 import index
from .auction_watch_v119 import timestamp
from .transfer import hash_ok


def normal(text):
    return ' '.join(unicodedata.normalize('NFKC',text).casefold().split())


def search(root, *, query='', mode=None, min_quantity=None, max_total_cents=None,
           coverage='all', since=None, until=None, order='newest'):
    if not isinstance(query,str) or len(query)>200 or any(ord(c)<32 for c in query):
        raise ValueError('Invalid query')
    if mode not in (None,'fixture','authorized_read') or coverage not in ('all','none','partial','complete') or order not in ('newest','oldest','cost'):
        raise ValueError('Invalid filter')
    for value in (min_quantity,max_total_cents):
        if value is not None and (type(value) is not int or value<0):raise ValueError('Invalid numeric filter')
    start=timestamp(since) if since is not None else None
    end=timestamp(until) if until is not None else None
    if start is not None and end is not None and start>=end:raise ValueError('Invalid time interval')
    tokens=normal(query).split();base=index(root);rows=[]
    for group in base['groups']:
        if mode is not None and group['mode']!=mode:continue
        for s in group['snapshots']:
            total=s['bid_cents']+s['shipping_cents'];when=timestamp(s['frozen_at'])
            if min_quantity is not None and s['quantity']<min_quantity:continue
            if max_total_cents is not None and total>max_total_cents:continue
            if start is not None and when<start or end is not None and when>=end:continue
            if not all(t in normal(s['title']+' '+group['listing_id']+' '+s['snapshot']) for t in tokens):continue
            best=max((a['priced'] for a in s['analyses']),default=0)
            status='none' if best==0 else 'complete' if best==s['quantity'] else 'partial'
            if coverage!='all' and status!=coverage:continue
            rows.append(dict(s,mode=group['mode'],listing_id=group['listing_id'],total_cents=total,best_priced=best,coverage=status))
    if order=='cost':rows.sort(key=lambda r:(r['total_cents'],r['snapshot']))
    else:rows.sort(key=lambda r:(timestamp(r['frozen_at']),r['snapshot']),reverse=order=='newest')
    return dict(schema='jarvis-catalog-search-v170',ok=base['ok'],errors=base['errors'],rows=rows,
                verified_snapshots=base['verified_snapshots'],verified_bundles=base['verified_bundles'],matched=len(rows),historical_only=True,live_actions=False)
