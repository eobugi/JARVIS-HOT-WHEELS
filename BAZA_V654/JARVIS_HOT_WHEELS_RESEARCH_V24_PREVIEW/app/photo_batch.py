"""EBAY22: explicitly mapped local photo batches; all-or-nothing SQLite update."""
from pathlib import Path
from hashlib import sha256
from dataclasses import replace,asdict
import json,re
from .intake import image_type

def map_files(mapping,names):
    """Explicit filename to SKU. Reject ambiguity rather than infer browser order."""
    if len(set(names))!=len(names) or any(not isinstance(n,str) or not n or '/' in n or '\\' in n or ';' in n or '\n' in n or '\r' in n for n in names):raise ValueError('Nazwy plików muszą być unikalne, bez ścieżek i średników')
    byname={}
    for line in mapping.splitlines():
        parts=line.split(';')
        if len(parts)!=2:raise ValueError('Każdy wiersz: nazwa pliku;SKU')
        name,sku=parts
        if not name or not sku or name in byname or sku!=sku.strip():raise ValueError('Nieprawidłowe przypisanie pliku')
        byname[name]=sku
    if set(byname)!=set(names):raise ValueError('Mapa musi dokładnie odpowiadać wybranym plikom')
    return [byname[n] for n in names]

def append_batch(stock,photo_dir,skus,uploads,confirmed):
    if confirmed is not True:raise ValueError('Potwierdź przypisanie każdego zdjęcia do fizycznej sztuki')
    if not 1<=len(uploads)<=40 or len(skus)!=len(uploads):raise ValueError('Wymagane 1 do 40 zdjęć i tyle samo SKU w kolejności plików')
    if sum(map(len,uploads))>60*1024*1024:raise ValueError('Partia maks. 60 MiB')
    root=Path(photo_dir).resolve();root.mkdir(mode=0o700,parents=True,exist_ok=True)
    grouped={}; created=[]; seen={}
    for s,data in zip(skus,uploads):
        if not 0<len(data)<=12*1024*1024:raise ValueError('Rozmiar zdjęcia maks. 12 MiB')
        p=root/(sha256(data).hexdigest()+image_type(data))
        if p in seen:raise ValueError('Powtórzone zdjęcie w partii')
        seen[p]=data;grouped.setdefault(s,[]).append(str(p))
    db=stock.db
    try:
        with db:
            db.execute('BEGIN IMMEDIATE')
            cars=stock.catalog.all(); bysku={c.sku:c for c in cars}; owners={}
            for c in cars:
                for p in c.photos:owners.setdefault(p,set()).add(c.sku)
            for s,paths in grouped.items():
                c=bysku.get(s)
                if c is None:raise ValueError('Nieznane SKU: '+s)
                row=db.execute('SELECT status FROM units WHERE sku=?',(s,)).fetchone()
                if row and row[0]!='stock':raise ValueError('Sztuka nie jest przed szkicem')
                if db.execute('SELECT 1 FROM comps WHERE sku=?',(s,)).fetchone():raise ValueError('Sztuka ma porównania')
                # Preserve valid existing photos and require fresh manual review.
                for old in c.photos:
                    p=Path(old)
                    if p.parent!=root or p.is_symlink() or not p.is_file() or not re.fullmatch(r'[a-f0-9]{64}\.(jpg|png|webp)',p.name) or sha256(p.read_bytes()).hexdigest()!=p.stem:raise ValueError('Istniejące zdjęcie wymaga kontroli')
                if len(c.photos)+len(paths)>8:raise ValueError('Maksymalnie 8 zdjęć jednej sztuki')
                if any(p in owners for p in paths):raise ValueError('Zdjęcie już przypisane w katalogu')
            for p,data in seen.items():
                if p.is_symlink():raise ValueError('Niedozwolony link symboliczny')
                if p.exists():
                    if p.read_bytes()!=data:raise ValueError('Niezgodność zdjęcia')
                else:
                    with p.open('xb') as f:created.append(p);f.write(data)
            for s,paths in grouped.items():
                c=replace(bysku[s],photos=bysku[s].photos+tuple(paths),confidence='unknown')
                db.execute('UPDATE cars SET payload=? WHERE sku=?',(json.dumps(asdict(c),ensure_ascii=False),s))
        return {'photos':len(uploads),'units':len(grouped),'confirmation_reset':True}
    except Exception:
        for p in created:p.unlink(missing_ok=True)
        raise
