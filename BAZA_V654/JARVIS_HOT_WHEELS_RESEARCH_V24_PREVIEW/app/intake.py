"""Local photo intake and human review. No external transfer."""
from pathlib import Path
from hashlib import sha256
from dataclasses import replace,asdict
import json,uuid
from .catalog import Car
from .identify import photo_evidence
from .stock import label

def image_type(data):
    if data.startswith(b'\xff\xd8\xff'): return '.jpg'
    if data.startswith(b'\x89PNG\r\n\x1a\n'): return '.png'
    if data[:4]==b'RIFF' and data[8:12]==b'WEBP': return '.webp'
    raise ValueError('Obsługiwane pliki: JPEG, PNG, WebP; HEIC najpierw przekonwertuj lokalnie')

def add_car(catalog, photo_dir, values, uploads, confirmed=False):
    if type(confirmed) is not bool: raise ValueError('Potwierdzenie')
    if len(uploads)>8: raise ValueError('Maksymalnie 8 zdjęć jednej sztuki')
    photo_dir=Path(photo_dir).resolve(); photo_dir.mkdir(parents=True,exist_ok=True,mode=0o700)
    files=[]; created=[]
    try:
        for data in uploads:
            if not 0<len(data)<=12*1024*1024: raise ValueError('Rozmiar zdjęcia maks. 12 MiB')
            suffix=image_type(data); p=photo_dir/(sha256(data).hexdigest()+suffix)
            if not p.exists():
                with p.open('xb') as f: f.write(data)
                created.append(p)
            elif p.read_bytes()!=data: raise ValueError('Niezgodność pliku zdjęcia')
            files.append(str(p))
        if files: photo_evidence(files)
        v=dict(values); v['sku']=v.get('sku') or 'HW-'+uuid.uuid4().hex[:16].upper()
        v['photos']=files; v['confidence']='confirmed' if confirmed else 'unknown'
        if confirmed and not files: raise ValueError('Potwierdzenie wymaga zdjęć')
        car=Car(**v); catalog.add_many([car]); return car
    except Exception:
        for p in created: p.unlink(missing_ok=True)
        raise

def review_car(stock,sku,values,confirmation):
    if confirmation!='CONFIRM_MANUAL_REVIEW': raise ValueError('Potwierdź ręczną identyfikację')
    c=stock.catalog.get(sku); photo_evidence(list(c.photos))
    allowed=set(asdict(c))-{'sku','photos','confidence'}
    if not set(values)<=allowed: raise ValueError('Niedozwolone pole')
    updated=replace(c,**values,confidence='confirmed')
    db=stock.db
    with db:
        db.execute('BEGIN IMMEDIATE')
        row=db.execute('SELECT status FROM units WHERE sku=?',(sku,)).fetchone()
        if row and row[0]!='stock': raise ValueError('Edycja tylko przed przygotowaniem szkicu')
        if db.execute('SELECT 1 FROM comps WHERE sku=?',(sku,)).fetchone(): raise ValueError('SKU ma porównania; zachowaj ich tożsamość')
        db.execute('UPDATE cars SET payload=? WHERE sku=?',(json.dumps(asdict(updated),ensure_ascii=False),sku))
    return updated

def attach_photos(stock,sku,photo_dir,uploads):
    if not uploads or len(uploads)>8: raise ValueError('Wybierz 1 do 8 zdjęć')
    c=stock.catalog.get(sku); folder=Path(photo_dir).resolve(); folder.mkdir(parents=True,exist_ok=True,mode=0o700)
    created=[]; files=[]
    try:
        for data in uploads:
            if not 0<len(data)<=12*1024*1024: raise ValueError('Rozmiar zdjęcia')
            p=folder/(sha256(data).hexdigest()+image_type(data))
            if not p.exists():
                with p.open('xb') as f: f.write(data)
                created.append(p)
            elif p.read_bytes()!=data: raise ValueError('Niezgodność zdjęcia')
            files.append(str(p))
        photo_evidence(files)
        with stock.db:
            stock.db.execute('BEGIN IMMEDIATE')
            row=stock.db.execute('SELECT status FROM units WHERE sku=?',(sku,)).fetchone()
            if row and row[0]!='stock': raise ValueError('Tylko sztuka przed szkicem')
            if stock.db.execute('SELECT 1 FROM comps WHERE sku=?',(sku,)).fetchone(): raise ValueError('Istnieją porównania')
            updated=replace(c,photos=tuple(files),confidence='unknown')
            stock.db.execute('UPDATE cars SET payload=? WHERE sku=?',(json.dumps(asdict(updated),ensure_ascii=False),sku))
        return updated
    except Exception:
        for p in created: p.unlink(missing_ok=True)
        raise
