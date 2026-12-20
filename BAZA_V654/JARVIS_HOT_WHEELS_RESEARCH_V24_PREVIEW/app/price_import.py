"""EBAY18: strictly local custom CSV of individual, manually reviewed price evidence."""
import csv,io
from .comps import Comp
from .search import iso,listing_key
HEADER=('record_id','sku','kind','item_price','shipping','event_date','source_url','evidence','source_note')
def parse(comps,text,as_of):
    if len(text)>2_000_000: raise ValueError('Za duży import')
    reader=csv.DictReader(io.StringIO(text.lstrip('\ufeff')),delimiter=';')
    if tuple(reader.fieldnames or [])!=HEADER: raise ValueError('Nieprawidłowy nagłówek CSV')
    end=iso(as_of); rows=[]; seen=set()
    for i,r in enumerate(reader,2):
        if len(rows)>=1000 or None in r or any(v is None for v in r.values()): raise ValueError(f'Nieprawidłowy wiersz {i} lub limit')
        r={k:v.strip() for k,v in r.items()}
        if r['evidence']=='synthetic' or iso(r['event_date'])>end: raise ValueError('Dane testowe lub przyszła data')
        if r['kind']=='sold' and r['evidence'] not in ('manual_product_research','authorized_export'): raise ValueError('Brak dowodu faktycznej ceny')
        key=listing_key(r['source_url'])
        if key is None: raise ValueError('Wymagany indywidualny link do oferty, nie agregat')
        group=(key,r['kind'])
        if group in seen: raise ValueError('Powtórzony rekord')
        seen.add(group)
        car=comps.catalog.get(r['sku']); rows.append(Comp(**r,currency='EUR',match_key=car.match_key()))
    if not rows: raise ValueError('Brak danych')
    return rows

def store(comps,text,as_of,confirmed):
    if confirmed is not True: raise ValueError('Potwierdź źródło, cenę i wariant')
    rows=parse(comps,text,as_of); comps.add_many(rows);return len(rows)
