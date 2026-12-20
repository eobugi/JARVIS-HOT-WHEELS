"""Import reviewed front/back observations atomically; preserve both originals per SKU."""
import json
from pathlib import Path
from hashlib import sha256
from dataclasses import asdict,replace
from . import research_workbench as work
from .intake import image_type
from .browse_preview import _pairs, _invalid_constant

def pair_import(catalog,photo_dir,observations,mapping,uploads,confirmed):
    if confirmed is not True:raise ValueError('Potwierdź przypisanie przodu i tyłu')
    if not 2<=len(uploads)<=80 or sum(len(b) for _,b in uploads)>60*1024*1024:raise ValueError('Limit 80 zdjęć / 60 MiB')
    pairs=json.loads(mapping,object_pairs_hook=_pairs,parse_constant=_invalid_constant)
    if not isinstance(pairs,dict) or not 1<=len(pairs)<=40 or any(not isinstance(k,str) or not isinstance(v,str) for k,v in pairs.items()):raise ValueError('Mapa przód: tył')
    files=dict(uploads)
    if len(files)!=len(uploads) or set(pairs)&set(pairs.values()) or len(set(pairs.values()))!=len(pairs) or set(files)!=set(pairs)|set(pairs.values()):raise ValueError('Każdy plik należy do dokładnie jednej pary')
    rows,fronts=work.observations(observations,[(n,files[n]) for n in pairs]);root=Path(photo_dir).resolve();root.mkdir(mode=0o700,parents=True,exist_ok=True)
    hashes=set(); allpaths={}
    for n,b in uploads:
        if Path(n).name!=n or '\\' in n or not 0<len(b)<=12*1024*1024:raise ValueError('Nazwa lub rozmiar zdjęcia')
        h=sha256(b).hexdigest()
        if h in hashes:raise ValueError('Powtórzony obraz')
        hashes.add(h);allpaths[n]=root/(h+image_type(b))
    db=catalog.db;created=[];result=[]
    try:
        with db:
            db.execute('BEGIN IMMEDIATE');cars=catalog.all();used={Path(p).stem for c in cars for p in c.photos}
            if hashes&used:raise ValueError('Zdjęcie już przypisane')
            import re
            num=max([int(c.sku[2:]) for c in cars if re.fullmatch(r'HW\d{6,12}',c.sku)] or [0])
            for n,p in allpaths.items():
                if p.is_symlink():raise ValueError('Dowiązanie')
                if p.exists():
                    if p.read_bytes()!=files[n]:raise ValueError('Niezgodne zdjęcie')
                else:
                    with p.open('xb') as f:created.append(p);f.write(files[n])
            from .catalog import Car
            for r in rows:
                num+=1;sku=f'HW{num:06d}';n=r['file']
                c=Car(sku,r['casting'],r['casting'],'Hot Wheels',r['series'],r['year_candidate'],r['code_candidate'],' '.join(x for x in (r['series_no'],r['markings']) if x),r['color'],'','',(str(allpaths[n]),str(allpaths[pairs[n]])),('Przód i tył przypisane ręcznie; kandydat. '+r['notes']).strip(),'tentative')
                db.execute('INSERT INTO cars VALUES (?,?)',(sku,json.dumps(asdict(c),ensure_ascii=False)));result.append(c)
    except Exception:
        for p in created:p.unlink(missing_ok=True)
        raise
    return result
