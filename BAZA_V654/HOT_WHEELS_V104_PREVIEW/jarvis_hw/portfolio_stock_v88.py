"""Unified stock and pick queue without merging databases."""
from collections import Counter
from decimal import Decimal
from .portfolio_sources_v87 import validate


def view(sources):
    validate(sources); active=[]; pending=[]; holds=[]; counts=Counter()
    for s in sources:
        r=s['report']; key=s['id']; counts.update(x['status'] for x in r['inventory'])
        active.extend(dict(x,collection=key) for x in r['storage']['active'])
        pending.extend(dict(x,collection=key) for x in r['storage']['pick_queue'])
        holds.extend(dict(x,collection=key) for x in r['dispatch'] if x['status']=='hold')
    sort=lambda r:(not bool(r['location']),r['location'].casefold(),r['collection'],r['sku'])
    active.sort(key=sort);pending.sort(key=sort);holds.sort(key=sort)
    cost=sum((Decimal(x['cost_eur']) for x in active),Decimal(0))
    if cost!=sum(Decimal(s['report']['remaining_inventory_cost_eur']) for s in sources):raise ValueError('Portfolio stock cost mismatch')
    return dict(active=active,pick_queue=pending,holds=holds,counts=dict(sorted(counts.items())),active_count=len(active),pending_count=len(pending),unlocated_active=sum(not x['location'] for x in active),unlocated_pending=sum(not x['location'] for x in pending),remaining_cost_eur=f'{cost:.2f}')


def search(stock,*,query='',location='',collection=''):
    if not all(isinstance(v,str) for v in (query,location,collection)):raise ValueError('Text filters required')
    return [x for x in stock['active'] if (not collection or x['collection']==collection) and (not location or x['location'].casefold()==location.casefold()) and query.casefold() in (x['sku']+' '+x['name']).casefold()]
