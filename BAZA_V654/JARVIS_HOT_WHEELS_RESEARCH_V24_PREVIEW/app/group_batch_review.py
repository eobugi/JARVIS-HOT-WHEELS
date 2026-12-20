"""Read several collection photos without equating card regions with physical stock."""
from .group_packet import read
from .group_review import review
from .group_search import sheet
from collections import Counter


def batch(packets,recognize=None):
    if not 1<=len(packets)<=4:raise ValueError('Wybierz od 1 do 4 paczek')
    manifests=[read(p)[0] for p in packets];ids=[m['source_sha256'] for m in manifests]
    if len(set(ids))!=len(ids):raise ValueError('Powtórzone zdjęcie źródłowe; wybierz jedną paczkę na zdjęcie')
    if sum(len(m['regions']) for m in manifests)>40:raise ValueError('Maks. 40 wycinków łącznie')
    rows=[r for p in packets for r in sheet(review(p,recognize))]
    names=Counter((r['model'].casefold(),r['series'].casefold()) for r in rows if r['model'])
    for r in rows:
        if r['model'] and names[(r['model'].casefold(),r['series'].casefold())]>1:
            r['status']+='; powtarzająca się nazwa, sprawdź odrębność i wariant'
    return dict(rows=rows,photos=len(ids),regions=len(rows),unresolved=sum(not r['model'] for r in rows),physical_count_confirmed=False)
