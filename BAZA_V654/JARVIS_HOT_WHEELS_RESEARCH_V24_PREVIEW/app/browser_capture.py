"""EBAY66: explicit user-supplied browser observations; no network or sale inference."""
import csv, io
from .market_match import canonical_item, screen
from .profit import money
from .search import iso
HEADER=('url','title','format','price','shipping','date')

def parse(text, as_of, car=None):
    if not isinstance(text,str) or len(text.encode())>500000: raise ValueError('Limit 500 KB')
    end=iso(as_of); rd=csv.DictReader(io.StringIO(text.lstrip('\ufeff')), delimiter='\t',strict=True)
    if tuple(rd.fieldnames or [])!=HEADER: raise ValueError('Nagłówki TSV: '+', '.join(HEADER))
    rows={}
    try:
        for i,r in enumerate(rd,1):
            if i>500 or None in r or any(v is None or len(v)>2000 for v in r.values()):raise ValueError('Błędny wiersz lub limit 500')
            r={k:v.strip() for k,v in r.items()};url,key=canonical_item(r['url'])
            if not r['title'] or len(r['title'])>300 or any(ord(c)<32 for c in r['title']):raise ValueError('Tytuł')
            if r['format'] not in ('fixed','auction','unknown') or iso(r['date'])>end:raise ValueError('Format lub data')
            price=str(money(r['price'])) if r['price'] else None
            shipping=str(money(r['shipping'])) if r['shipping'] else None
            if r['format'] in ('fixed','auction') and price is None:raise ValueError('Brak ceny')
            total=str(money(price)+money(shipping)) if r['format']=='fixed' and price is not None and shipping is not None else None
            x=dict(id=key,url=url,title=r['title'],kind=r['format'],price=price,shipping=shipping,total=total,date=r['date'],match=screen(car,r['title']) if car else None,source='user_supplied_unverified')
            if key in rows and rows[key]!=x:raise ValueError('Sprzeczne dane dla jednej oferty')
            rows[key]=x
    except csv.Error as e:raise ValueError('Nieprawidłowy TSV') from e
    if not rows:raise ValueError('Brak ofert')
    return list(rows.values())
