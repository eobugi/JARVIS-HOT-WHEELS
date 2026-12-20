"""Promote reviewed, current sold-evidence proposals into local drafts only."""
from .offer_pricing import proposals
from .batch import prepare
from .profit import money
from .identify import photo_evidence
from pathlib import Path
from datetime import date

def save(stock,comps,photo_dir,rows,as_of,confirmed):
    if confirmed is not True or not isinstance(rows,list) or not 1<=len(rows)<=500:raise ValueError('Potwierdź ceny, stan i zdjęcia każdej sztuki')
    if as_of!=date.today().isoformat():raise ValueError('Odczytaj aktualną propozycję na dziś')
    if any(not isinstance(r,dict) or set(r)!={'sku','price','condition_note_de','evidence_ids'} or not isinstance(r['sku'],str) for r in rows):raise ValueError('Nieprawidłowa partia')
    skus=[r['sku'] for r in rows];current={p['sku']:p for p in proposals(stock.catalog,comps,skus,as_of)};prepared=[]
    root=Path(photo_dir).resolve()
    for r in rows:
        p=current[r['sku']]
        if p['price'] is None or money(p['price'])!=money(r['price']) or p['evidence_ids']!=r['evidence_ids']:raise ValueError('Cena lub dowody zmieniły się; odśwież propozycje')
        c=stock.catalog.get(r['sku'])
        for item in photo_evidence(list(c.photos)):
            path=Path(item['path'])
            if path.parent!=root or path.stem!=item['sha256']:raise ValueError('Niezgodne zdjęcie')
        prepared.append(dict(sku=r['sku'],price=p['price'],price_source=p['price_basis']+' | '+', '.join(p['evidence_ids']),condition_note_de=r['condition_note_de'],reviewed=True))
    return prepare(stock,prepared)
