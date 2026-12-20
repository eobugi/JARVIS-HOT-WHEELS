"""EBAY06: human photo observations, exact-field candidate matching and explicit review."""
from pathlib import Path
from hashlib import sha256
from dataclasses import asdict,replace
from .catalog import Car
from .search import ebay_url
import json
FIELDS=('manufacturer','casting','series','year','product_code','variant','color','package_condition','car_condition')
def photo_evidence(paths):
    if not isinstance(paths,list) or not paths: raise ValueError('Wymagane lokalne zdjęcia')
    out=[]
    for p in paths:
        f=Path(p)
        if f.suffix.lower() not in ('.jpg','.jpeg','.png','.webp','.heic') or not f.is_file(): raise ValueError('Brak pliku zdjęcia: '+str(f))
        if not 0<f.stat().st_size<=50*1024*1024: raise ValueError('Rozmiar zdjęcia')
        out.append({'path':str(f.resolve()),'sha256':sha256(f.read_bytes()).hexdigest()})
    if len({x['sha256'] for x in out})!=len(out): raise ValueError('Powtórzone zdjęcie')
    return out

def review(catalog,paths,observations):
    if not isinstance(observations,dict) or not set(observations)<=set(FIELDS) or any(not isinstance(v,str) or not v.strip() for v in observations.values()): raise ValueError('Obserwacje muszą być jawne i niepuste')
    photos=photo_evidence(paths); candidates=[]
    for car in catalog.all():
        if not observations: continue
        matches=[k for k,v in observations.items() if getattr(car,k).casefold()==v.strip().casefold()]
        if len(matches)==len(observations): candidates.append({'sku':car.sku,'name':car.name,'matched':matches,'catalog_confidence':car.confidence})
    query=' '.join(['Hot Wheels']+[observations[k] for k in ('casting','product_code','series','year') if k in observations])
    return {'photos':photos,'observations':observations,'candidates':candidates,'confidence':'tentative' if candidates else 'unknown','missing':[k for k in FIELDS if k not in observations],'search_url':ebay_url(query),'automatic_image_recognition':False}

def approve(catalog,packet,car,reviewer,confirmation):
    if confirmation!='CONFIRM_MANUAL_REVIEW' or not isinstance(reviewer,str) or not reviewer.strip(): raise ValueError('Wymagany ręczny przegląd')
    if car.confidence!='confirmed': raise ValueError('Brak potwierdzonej identyfikacji')
    current=review(catalog,[x['path'] for x in packet['photos']],packet['observations'])
    if current['photos']!=packet['photos']: raise ValueError('Zdjęcia zmieniły się')
    for k,v in current['observations'].items():
        if getattr(car,k).casefold()!=v.strip().casefold(): raise ValueError('Sprzeczność: '+k)
    if set(current['observations'])!=set(FIELDS): raise ValueError('Najpierw uzupełnij wszystkie obserwacje; nie zgaduj wariantu/stanu')
    car=replace(car,photos=tuple(x['path'] for x in current['photos']))
    db=catalog.db
    db.execute('CREATE TABLE IF NOT EXISTS identification (sku TEXT PRIMARY KEY REFERENCES cars(sku), evidence TEXT NOT NULL)')
    with db:
        db.execute('INSERT INTO cars VALUES (?,?)',(car.sku,json.dumps(asdict(car),ensure_ascii=False)))
        db.execute('INSERT INTO identification VALUES (?,?)',(car.sku,json.dumps({'reviewer':reviewer,'packet':current},ensure_ascii=False)))
    return car
