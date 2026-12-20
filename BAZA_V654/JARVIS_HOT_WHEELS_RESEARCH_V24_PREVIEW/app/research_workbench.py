"""EBAY46-50: offline research desk. Observations are supplied, not inferred by code."""
from dataclasses import asdict
from hashlib import sha256
from pathlib import Path
import json,re,sqlite3
from .search import ebay_url,listing_key,iso
from .catalog import Car
from .intake import image_type
from .profit import money,evaluate,count
from .drafts import COLORS

FIELDS={'file','sha256','casting','series','series_no','color','markings','year_candidate','code_candidate','notes'}
COLORS_DE={'white':'weiß','blue':'blau','red':'rot','black':'schwarz','gold':'gold','silver':'silber','green':'grün'}

def queries(casting,series='',color='',markings='',code='',year=''):
    vals=[casting,series,color,markings,code,year]
    if any(not isinstance(v,str) or len(v)>180 or any(ord(x)<32 for x in v) for v in vals) or not casting.strip():raise ValueError('Nieprawidłowe cechy wyszukiwania')
    short=re.sub(r"^Custom\s+|^['’]?\d{2}\s+",'',casting.strip(),flags=re.I)
    short=re.sub(r"^['’]?\d{2}\s+",'',short)
    base='Hot Wheels '+short
    variants=[('Nadruki / sponsor',base+' '+markings),('Kod kandydata','Hot Wheels '+code),('Kolor DE',base+' '+COLORS_DE.get(color.casefold(),color)),('Seria',base+' '+series),('Rocznik kandydata',base+' '+year),('Pełna nazwa','Hot Wheels '+casting),('Nazwa uproszczona',base)]
    present=[bool(markings.strip()),bool(code.strip()),bool(color.strip()),bool(series.strip()),bool(year.strip()),True,True]
    marks=markings.strip().split()
    if len(marks)>1:
        token=marks[0].strip(',;')
        if len(token)>=2:
            variants.insert(0,('Krótki nadruk / sponsor',base+' '+token));present.insert(0,True)
    if series.strip() and color.strip():
        variants.append(('Seria i kolor',base+' '+series+' '+COLORS_DE.get(color.casefold(),color)));present.append(True)
    if series.strip() and year.strip():
        variants.append(('Seria i rocznik',base+' '+series+' '+year));present.append(True)
    seen=set(); out=[]
    for (why,q),ok in zip(variants,present):
        q=' '.join(q.split())
        if ok and q.casefold() not in seen:
            seen.add(q.casefold());out.append(dict(reason=why,query=q,active=ebay_url(q),sold=ebay_url(q,True), international=ebay_url(q,domestic=False), international_sold=ebay_url(q,True,domestic=False)))
    return out

def observations(text,uploads):
    """Strictly bind externally read observations to exact original bytes, one front per unit."""
    if len(text)>200000:raise ValueError('Za duży opis')
    rows=json.loads(text)
    if not isinstance(rows,list) or not 1<=len(rows)<=40 or len(rows)!=len(uploads):raise ValueError('1 do 40 sztuk, jeden plik na sztukę')
    if sum(len(b) for _,b in uploads)>60*1024*1024:raise ValueError('Partia maks. 60 MiB')
    files={};digests=set()
    for n,b in uploads:
        if not isinstance(n,str) or Path(n).name!=n or '\\' in n or n in files or not 0<len(b)<=12*1024*1024:raise ValueError('Nazwa lub rozmiar zdjęcia')
        suffix=image_type(b); h=sha256(b).hexdigest()
        if h in digests:raise ValueError('Powtórzone zdjęcie')
        digests.add(h);files[n]=(h,suffix,b)
    seen=set();out=[]
    for r in rows:
        if not isinstance(r,dict) or set(r)!=FIELDS or any(not isinstance(v,str) or v!=v.strip() or len(v)>500 or any(ord(x)<32 for x in v) for v in r.values()):raise ValueError('Nieprawidłowy rekord obserwacji')
        n=r['file']
        if n in seen or n not in files or r['sha256']!=files[n][0]:raise ValueError('Zdjęcie niezgodne z obserwacją')
        if not r['casting'] or (r['year_candidate'] and not re.fullmatch(r'\d{4}',r['year_candidate'])) or (r['code_candidate'] and not re.fullmatch(r'[A-Z0-9]{5}',r['code_candidate'])):raise ValueError('Nieprawidłowy casting lub kandydat')
        seen.add(n); out.append(r)
    return out,files

def manifest(uploads):
    """Generate empty observation packet; no model, no network."""
    if not 1<=len(uploads)<=40:raise ValueError('1 do 40 zdjęć')
    rows=[dict(file=n,sha256=sha256(b).hexdigest(),casting='',series='',series_no='',color='',markings='',year_candidate='',code_candidate='',notes='') for n,b in uploads]
    # validate shape and limits without inventing casting in output
    observations(json.dumps([dict(r,casting='VALIDATION_ONLY') for r in rows]),uploads)
    return rows

def import_observations(catalog,photo_dir,text,uploads,confirmed):
    if confirmed is not True:raise ValueError('Potwierdź jedną fizyczną sztukę na zdjęcie')
    rows,files=observations(text,uploads); root=Path(photo_dir).resolve();root.mkdir(mode=0o700,parents=True,exist_ok=True)
    db=catalog.db;created=[]; result=[]
    try:
        with db:
            db.execute('BEGIN IMMEDIATE')
            cars=catalog.all();used={c.sku for c in cars}; owners={Path(p).name.split('.')[0] for c in cars for p in c.photos}
            # Never reuse an existing SKU. Existing long SKU stays unchanged.
            num=max([int(s[2:]) for s in used if re.fullmatch(r'HW\d{6,12}',s)] or [0])
            for r in rows:
                h,suffix,b=files[r['file']];p=root/(h+suffix)
                if h in owners or p.is_symlink():raise ValueError('Zdjęcie już przypisane lub dowiązanie')
                if p.exists():
                    if p.read_bytes()!=b:raise ValueError('Niezgodny plik')
                else:
                    with p.open('xb') as f:created.append(p);f.write(b)
                num+=1; sku=f'HW{num:06d}'
                # candidates explicitly labelled in source; not approved identity or condition
                c=Car(sku,r['casting'],r['casting'],'Hot Wheels',r['series'],r['year_candidate'],r['code_candidate'],r['series_no']+' '+r['markings'] if r['series_no'] and r['markings'] else r['series_no'] or r['markings'],r['color'],'','',(str(p),),'Obserwacje z fotografii; kandydaci do weryfikacji. '+(r['notes'] or 'Brak potwierdzenia tyłu karty.'),'tentative')
                db.execute('INSERT INTO cars VALUES (?,?)',(sku,json.dumps(asdict(c),ensure_ascii=False)));result.append(c)
    except Exception:
        for p in created:p.unlink(missing_ok=True)
        raise
    return result

def price_coverage(catalog,comps,skus,as_of,costs,days,synthetic=False):
    if not 1<=len(skus)<=1000 or len(skus)!=len(set(skus)):raise ValueError('Unikalne SKU 1 do 1000')
    iso(as_of);count(days); rows=[]; low=[]; med=[]
    for sku in skus:
        c=catalog.get(sku);row=dict(sku=sku,name=c.name,active=None,sold=None,estimate=None,reason='Wymagana potwierdzona identyfikacja i stan')
        if c.confidence=='confirmed':
            s=comps.summarize(sku,as_of,90,synthetic); row.update(active=s['active']['count'],sold=s['sold']['count'],asking_median=s['active']['median_item_eur'],reason='Mniej niż 3 potwierdzone sprzedaże')
            if s['sold']['count']>=3:
                row.update(estimate=s['sold']['median_item_eur'],reason='Oparta na udokumentowanych sprzedażach');low.append(s['sold']['min_item_eur']);med.append(row['estimate'])
        rows.append(row)
    # partial subtotal is not value of entire collection, no zero imputation
    return dict(rows=rows,priced=len(low),total=len(skus),known_subtotal_eur=sum(med,money('0')),forecast=evaluate(costs,low,days) if len(low)==len(skus) else None,synthetic=synthetic)

def listing_previews(catalog,skus):
    if not 1<=len(skus)<=500 or len(set(skus))!=len(skus):raise ValueError('Unikalne SKU 1 do 500')
    out=[]
    for sku in skus:
        c=catalog.get(sku); parts=['Hot Wheels',c.casting or c.name,COLORS.get(c.color.casefold(),c.color),c.series,c.product_code if c.confidence=='confirmed' else '']
        title=' '.join(x for x in parts if x)
        while len(title)>80 and len(parts)>2:parts.pop();title=' '.join(x for x in parts if x)
        if len(title)>80:title=None
        # No guesses about packaging or price. Never publish or save as ready draft.
        out.append(dict(sku=sku,title=title,description='Modell: '+(c.casting or c.name)+'\nSerie: '+(c.series or 'noch zu prüfen')+'\nFarbe: '+(COLORS.get(c.color.casefold(),c.color) or 'noch zu prüfen')+'\nZustand: noch zu prüfen.',price=None,photo_count=len(c.photos),review_required=True,publish_permitted=False))
    return out
