"""V18: bridge V17 photo review to existing sold research and pre-purchase forecast.
No database, network, automatic identity confirmation or listing action.
"""
import json,re
from hashlib import sha256
from pathlib import Path
from collections import defaultdict
from datetime import date
from decimal import Decimal, ROUND_FLOOR
from app.unowned_lot import load, text, LocalCatalog, identity
from app.catalog import Car
from app.variant_reference import references
from app.search import ebay_url
from app.product_research_review import prepare, reviewed, export_report
from app.research_portfolio import portfolio
from app.profit import count, dec, evaluate, signed_round
from preview_v17.review import validate, decisions, manual_rows
from preview_v15.name_match import compact

FIELDS=('casting','series','year','code','variant','color','package','condition','evidence')
SCHEMA='jarvis-photo-lot-v18'
def digest(b):return sha256(b).hexdigest()
def read(p,limit=1500000):
    p=Path(p)
    if p.is_symlink() or not p.is_file() or p.stat().st_size>limit:raise ValueError('Niedostępny lub za duży plik: '+p.name)
    return p.read_bytes()

def photo_rows(folder):
    """Replay original evidence and human decisions, do not trust derived queue."""
    folder=Path(folder)
    if folder.is_symlink():raise ValueError('Dowiązanie katalogu')
    src=[p for p in folder.iterdir() if p.name in ('source.jpg','source.png','source.webp')]
    if len(src)!=1:raise ValueError('Wymagane jedno zdjęcie')
    b=read(src[0],12*1024*1024); scan=read(folder/'scan.json',16*1024*1024); page=read(folder/'review.html',32*1024*1024)
    hashes=load(read(folder/'evidence_hashes.json'))
    if hashes!={src[0].name:digest(b),'scan.json':digest(scan),'review.html':digest(page)}:raise ValueError('Zmiana dowodów V17')
    r=load(scan,16*1024*1024);validate(r,b)
    rc=read(folder/'review.csv',500000);mc=read(folder/'manual.csv',500000)
    rows=decisions(r,rc.decode('utf-8-sig'))+manual_rows(r,mc.decode('utf-8-sig'))
    # Pending/rejected OCR still remains a region to check. No forced count.
    boxes={x['id']:x['box'] for x in r['labels']}
    out=[]
    for x in rows:
        box=x.get('box',boxes.get(x['id']))
        out.append(dict(id=x['id'],photo=digest(b),box=box,reviewed_name=x['name'] if x['name_reviewed'] else '',name_decision=x['decision'],name_note=x['note']))
    return dict(photo=digest(b),scan_sha256=digest(scan),review_sha256=digest(rc),manual_sha256=digest(mc),native_ocr=r['native_ocr'],rows=out)

def intake(folders,declared_quantity):
    count(declared_quantity)
    if not 1<=len(folders)<=8 or declared_quantity>1000:raise ValueError('1 do 8 zdjęć, maks. 1000 deklarowanych sztuk')
    sources=[photo_rows(p) for p in folders]
    if len({s['photo'] for s in sources})!=len(sources):raise ValueError('Powtórzone zdjęcie')
    rows=[dict(x,status='pending',duplicate_of='',**dict.fromkeys(FIELDS,'')) for s in sources for x in s['rows']]
    for r in rows:r['casting']=r['reviewed_name']
    result=dict(schema=SCHEMA,declared_quantity=declared_quantity,source_evidence=[{k:v for k,v in s.items() if k!='rows'} for s in sources],rows=rows)
    validate_lot(result);return result

def validate_lot(lot):
    if not isinstance(lot,dict) or set(lot)!={'schema','declared_quantity','source_evidence','rows'} or lot['schema']!=SCHEMA:raise ValueError('Nieprawidłowy arkusz V18')
    q=count(lot['declared_quantity']);sources=lot['source_evidence']; rows=lot['rows']
    if q>1000 or not isinstance(sources,list) or not 1<=len(sources)<=8 or not isinstance(rows,list) or len(rows)>1000:raise ValueError('Limit arkusza')
    photos=set()
    for s in sources:
        if set(s)!={'photo','scan_sha256','review_sha256','manual_sha256','native_ocr'} or any(not isinstance(s[k],str) or not re.fullmatch('[a-f0-9]{64}',s[k]) for k in ('photo','scan_sha256','review_sha256','manual_sha256')) or type(s['native_ocr']) is not bool or s['photo'] in photos:raise ValueError('Nieprawidłowe źródło')
        photos.add(s['photo'])
    by={};cars=[]
    from preview_v16.layout_labels import box_valid
    for r in rows:
        if set(r)!=set(FIELDS)|{'id','photo','box','reviewed_name','name_decision','name_note','status','duplicate_of'}:raise ValueError('Nieprawidłowe pola')
        for k in set(r)-{'box'}:text(r[k])
        if r['photo'] not in photos or not re.fullmatch(r['photo'][:16]+r'-[LM]\d{4}',r['id']) or r['id'] in by or not box_valid(r['box']):raise ValueError('Błędny lub powtórzony obszar')
        if r['name_decision'] not in ('accept','correct','manual','reject','pending') or bool(r['reviewed_name'])!=(r['name_decision'] in ('accept','correct','manual')):raise ValueError('Niespójna decyzja nazwy')
        by[r['id']]=r
        if r['status'] not in ('pending','distinct','duplicate','not_car'):raise ValueError('Nieznany status')
        if r['status']!='duplicate' and r['duplicate_of']:raise ValueError('Nieprawidłowe odwołanie')
        if r['status']!='pending' and not r['evidence']:raise ValueError('Wymagany dowód ręcznego przeglądu')
        if r['status']=='distinct':
            if not all(r[k] for k in FIELDS) or not re.fullmatch('[A-Z0-9]{5}',r['code']) or not re.fullmatch('[0-9]{4}',r['year']) or r['package'] not in ('sealed','opened','loose','damaged') or r['condition'] not in ('new','used','damaged'):raise ValueError('Brak pełnego wariantu lub stanu')
            cars.append(Car(r['id'],r['casting'],r['casting'],'Hot Wheels',r['series'],r['year'],r['code'],r['variant'],r['color'],r['package'],r['condition'],(),r['evidence'],'confirmed'))
    for r in rows:
        if r['status']=='duplicate' and (r['duplicate_of'] not in by or by[r['duplicate_of']]['status']!='distinct'):raise ValueError('Duplikat musi wskazać odrębną sztukę')
    if len(cars)>q:raise ValueError('Odrębnych sztuk więcej niż deklaracja')
    return cars

def variant_options(lot):
    validate_lot(lot); refs=references();out=[]
    for r in lot['rows']:
        if r['status']!='pending' or not r['casting']:continue
        options=[]
        for ref in refs:
            if compact(ref['casting'])!=compact(r['casting']):continue
            conflicts=[k for k in ('series','year','code','color') if r[k] and r[k].casefold()!=ref[k].casefold()]
            options.append(dict(reference=ref,conflicts=conflicts,confirmed=False))
        out.append(dict(id=r['id'],model=r['casting'],options=options,need_back_photo=True,confirmed=False))
    return out

def queue(lot):
    groups=defaultdict(list)
    for c in validate_lot(lot):groups[c.match_key()].append(c)
    return [dict(sku=cs[0].sku,identity=identity(cs[0]),model=cs[0].casting,code=cs[0].product_code,series=cs[0].series,color=cs[0].color,variant=cs[0].variant,condition=cs[0].package_condition+'/'+cs[0].car_condition,quantity=len(cs),query='Hot Wheels '+cs[0].product_code,active=ebay_url('Hot Wheels '+cs[0].product_code),sold=ebay_url('Hot Wheels '+cs[0].product_code,True)) for cs in groups.values()]

def research(lot,sku,raw):
    c=LocalCatalog(validate_lot(lot)).get(sku);return prepare(raw,c.product_code,c)

def report(lot,sku,raw,selected,confirmed):
    c=LocalCatalog(validate_lot(lot)).get(sku)
    return dict(schema='jarvis-v18-research-v1',identity=identity(c),sku=sku,raw=raw,selected=selected,review=reviewed(raw,c.product_code,c,selected,confirmed))

def valuation(lot,reports,as_of):
    end=date.fromisoformat(as_of)
    if end.isoformat()!=as_of:raise ValueError('Data ISO')
    cars=validate_lot(lot);cat=LocalCatalog(cars);sources=[]
    if len(reports)>100:raise ValueError('Maks. 100 raportów')
    for r in reports:
        if not isinstance(r,dict) or set(r)!={'schema','identity','sku','raw','selected','review'} or r['schema']!='jarvis-v18-research-v1':raise ValueError('Nieprawidłowy raport')
        if r['identity']!=identity(cat.get(r['sku'])) or r!=report(lot,r['sku'],r['raw'],r['selected'],True):raise ValueError('Zmiana wariantu lub raportu')
        sources.append(export_report(r['review']))
    if sources:result=portfolio(cat,[c.sku for c in cars],sources,as_of,True)
    else:result=dict(rows=[dict(sku=c.sku,name=c.name,code=c.product_code,estimate=None,reason='Brak raportu') for c in cars],priced=0,total=len(cars),subtotal='0.00',verified=False,approved_for_pricing=False,as_of=as_of)
    pending=sum(r['status']=='pending' for r in lot['rows']); declared=lot['declared_quantity'];priced=result['priced']
    result.update(declared_quantity=declared,distinct=len(cars),pending_regions=pending,unidentified_quantity=declared-len(cars),unpriced_quantity=declared-priced,complete=priced==declared and pending==0,physical_count_confirmed=False,contains_mock_ocr=any(not s['native_ocr'] for s in lot['source_evidence']))
    return result

def forecast(lot,reports,as_of,costs,days,sell_percent,discount_percent):
    v=valuation(lot,reports,as_of);count(days);sell=dec(sell_percent);discount=dec(discount_percent)
    if sell>100 or discount>100:raise ValueError('Zakres procentów')
    values=sorted(Decimal(r['estimate']) for r in v['rows'] if r['estimate'] is not None)
    n=int((Decimal(len(values))*sell/100).to_integral_value(rounding=ROUND_FLOOR));gross=[signed_round(x*(100-discount)/100) for x in values[:n]]
    f=evaluate(costs,gross,days);partial=f.pop('max_purchase_eur');f.pop('target_possible_even_free')
    return dict(coverage=v,forecast=f,assumed_sold=n,partial_ceiling_eur=partial if n else None,full_ceiling_eur=partial if n and v['complete'] else None,assumptions=dict(sell_percent=str(sell),discount_percent=str(discount),unsold_value_eur='0.00',one_order_per_car=True),verified=False,approved_for_pricing=False)

def verify_sources(lot,folders):
    """Re-read V17 source snapshots; only editable identity/disposition fields may change."""
    validate_lot(lot);fresh=intake(folders,lot['declared_quantity'])
    keys=('id','photo','box','reviewed_name','name_decision','name_note')
    def projection(rows):return {r['id']:{k:r[k] for k in keys} for r in rows}
    if sorted(lot['source_evidence'],key=lambda x:x['photo'])!=sorted(fresh['source_evidence'],key=lambda x:x['photo']) or projection(lot['rows'])!=projection(fresh['rows']):raise ValueError('Zmienione źródła lub lista etykiet; przygotuj nowy arkusz')
    return True
