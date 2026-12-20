"""EBAY82: source snapshots with explicit status and freshness. No network or sale inference."""
import json
from .search import iso
from .market_match import canonical_item
from .profit import money,signed_round
from .lot_screen import quantity_hint
from .browse_preview import _pairs,_invalid_constant
STATUSES={'ended_no_bids','ended_unknown','unavailable','cached_fixed','cached_auction','live_fixed','live_auction'}
FIELDS={'url','title','status','price','shipping','checked_on','source_on','note'}

def inspect(text,as_of):
    if not isinstance(text,str) or len(text.encode())>500000:raise ValueError('Limit 500 KB')
    end=iso(as_of); rows=json.loads(text,object_pairs_hook=_pairs,parse_constant=_invalid_constant)
    if not isinstance(rows,list) or not 1<=len(rows)<=500:raise ValueError('1 do 500 obserwacji')
    out=[]; seen=set()
    for r in rows:
        if not isinstance(r,dict) or set(r)!=FIELDS:raise ValueError('Nieprawidłowe pola obserwacji')
        if any(not isinstance(v,str) or len(v)>2000 for v in r.values()):raise ValueError('Nieprawidłowe wartości')
        url,key=canonical_item(r['url']); checked=iso(r['checked_on']); source=iso(r['source_on']) if r['source_on'] else None
        if key in seen or checked>end or source and source>checked or r['status'] not in STATUSES or not r['note'].strip() or not r['title'].strip():raise ValueError('Powtórzenie, data, status lub brak dowodu')
        seen.add(key); status=r['status']; price=money(r['price']) if r['price'] else None; ship=money(r['shipping']) if r['shipping'] else None
        if status=='unavailable' and (price is not None or ship is not None):raise ValueError('Niedostępna strona bez ceny')
        if status!='unavailable' and price is None:raise ValueError('Brak ceny w obserwacji')
        if status.startswith('live_') and source!=checked:raise ValueError('Bieżąca obserwacja wymaga daty źródła zgodnej z datą sprawdzenia')
        qty=quantity_hint(r['title']); review=status=='live_fixed' and checked==end and qty is not None and ship is not None
        unit=signed_round((price+ship)/qty) if review else None
        out.append({**r,'url':url,'id':key,'quantity_hint':qty,'unit_hint':str(unit) if unit is not None else None,'review_today':review,'sale_confirmed':False,'auto_save':False})
    return out
