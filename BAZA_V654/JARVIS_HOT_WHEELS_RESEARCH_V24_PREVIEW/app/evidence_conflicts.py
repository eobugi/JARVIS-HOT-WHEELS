"""EBAY74: identify contradictory evidence, without deleting historical records."""
from collections import defaultdict
from .search import listing_key

def conflicts(rows):
    by=defaultdict(list)
    for r in rows:
        key=listing_key(r.source_url)
        if key is not None:by[(key,r.evidence=='synthetic')].append(r)
    result=[]
    for (key,synthetic),group in sorted(by.items()):
        terminal={r.kind for r in group if r.kind in ('sold','sold_price_unknown','ended_unsold')}
        reasons=[]
        if 'ended_unsold' in terminal and terminal & {'sold','sold_price_unknown'}:reasons.append('Sprzeczne zakończenie oferty')
        if len({r.match_key for r in group})>1:reasons.append('Ta sama oferta przypisana różnym wariantom lub stanom')
        if reasons:result.append({'listing_id':key,'synthetic':synthetic,'records':sorted(r.record_id for r in group),'reasons':reasons})
    return result
