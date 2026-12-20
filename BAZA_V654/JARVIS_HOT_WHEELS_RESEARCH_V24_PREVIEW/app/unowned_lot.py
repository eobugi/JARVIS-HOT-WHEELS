"""Local pre-purchase lot workflow. Nothing is imported into owned inventory."""
import json,re
from hashlib import sha256
from collections import defaultdict
from decimal import Decimal, ROUND_FLOOR
from .catalog import Car
from .search import ebay_url
from .product_research_review import reviewed,prepare,export_report
from .research_portfolio import portfolio
from .profit import dec,count,signed_round,evaluate

SCHEMA='jarvis-unowned-lot-v1'
FIELDS=('casting','series','year','code','variant','color','package','condition','evidence')

def encode(x):return json.dumps(x,ensure_ascii=False,indent=2).encode('utf-8')
def load(blob,limit=900000):
    if not isinstance(blob,bytes) or len(blob)>limit:raise ValueError('Nieprawidłowy rozmiar pliku')
    def pairs(xs):
        d={}
        for k,v in xs:
            if k in d:raise ValueError('Powtórzony klucz JSON')
            d[k]=v
        return d
    return json.loads(blob.decode('utf-8-sig'),object_pairs_hook=pairs)

def text(v,limit=500):
    if not isinstance(v,str) or len(v)>limit or v!=v.strip() or any(ord(c)<32 for c in v):raise ValueError('Nieprawidłowe pole tekstowe')
    return v

def region_id(source,region):
    if not isinstance(source,str) or not re.fullmatch('[a-f0-9]{64}',source) or not isinstance(region,str) or not re.fullmatch(r'R\d{2}C\d{2}\.png',region):raise ValueError('Nieprawidłowy identyfikator wycinka')
    return source+':'+region

# Stage 1: retain every region, never infer count or variant from OCR.
def draft(rows):
    if not isinstance(rows,list) or not 1<=len(rows)<=40:raise ValueError('1 do 40 wycinków')
    out=[]
    for r in rows:
        out.append(dict(id=region_id(r['source_sha256'],r['region']),ocr_model=text(r['model'],180),ocr_series=text(r['series'],180),candidate_codes=text(r['candidate_codes']),status='unresolved',duplicate_of='',**dict.fromkeys(FIELDS,'')))
        out[-1].update(casting=out[-1]['ocr_model'],series=out[-1]['ocr_series'])
    result=dict(schema=SCHEMA,rows=out);validate(result);return result

# Stage 2: explicit physical disposition and complete manually reviewed identity.
def validate(lot):
    if not isinstance(lot,dict) or set(lot)!={'schema','rows'} or lot['schema']!=SCHEMA or not isinstance(lot['rows'],list) or not 1<=len(lot['rows'])<=40:raise ValueError('Nieprawidłowy arkusz kolekcji')
    rows=lot['rows']; by={}; cars=[]
    for r in rows:
        if not isinstance(r,dict) or set(r)!=set(FIELDS)|{'id','ocr_model','ocr_series','candidate_codes','status','duplicate_of'}:raise ValueError('Nieprawidłowe pola arkusza')
        for k,v in r.items():text(v)
        if ':' not in r['id'] or region_id(*r['id'].split(':',1))!=r['id'] or r['id'] in by:raise ValueError('Powtórzony lub błędny wycinek')
        by[r['id']]=r
        if r['status'] not in ('unresolved','distinct','duplicate','not_car'):raise ValueError('Nieznany status wycinka')
        if r['status']!='duplicate' and r['duplicate_of']:raise ValueError('Odwołanie tylko dla duplikatu')
        if r['status'] in ('duplicate','not_car') and not r['evidence']:raise ValueError('Podaj powód wykluczenia')
        if r['status']=='distinct':
            if not all(r[k] for k in FIELDS) or not re.fullmatch('[A-Z0-9]{5}',r['code']) or not re.fullmatch('[0-9]{4}',r['year']) or r['package'] not in ('sealed','opened','loose','damaged') or r['condition'] not in ('new','used','damaged'):raise ValueError('Odrębna sztuka wymaga pełnej identyfikacji i stanu')
            cars.append(Car(r['id'],r['casting'],r['casting'],'Hot Wheels',r['series'],r['year'],r['code'],r['variant'],r['color'],r['package'],r['condition'],(),r['evidence'],'confirmed'))
    for r in rows:
        if r['status']=='duplicate' and (r['duplicate_of']==r['id'] or r['duplicate_of'] not in by or by[r['duplicate_of']]['status']!='distinct'):raise ValueError('Duplikat musi wskazać odrębną sztukę')
    return cars

class LocalCatalog:
    def __init__(self,cars):self.cars={c.sku:c for c in cars}
    def get(self,sku):
        if sku not in self.cars:raise ValueError('Nieznana odrębna sztuka w arkuszu')
        return self.cars[sku]

def identity(c):return sha256(c.match_key().encode()).hexdigest()

# Stage 3: one research task per exact identity, not merely per model or code.
def queue(lot,confirmed):
    if confirmed is not True:raise ValueError('Potwierdź ręcznie zweryfikowane pozycje arkusza')
    cars=validate(lot);groups=defaultdict(list)
    for c in cars:groups[c.match_key()].append(c)
    return [dict(sku=cs[0].sku,identity=identity(cs[0]),model=cs[0].casting,code=cs[0].product_code,variant=cs[0].variant,color=cs[0].color,condition=cs[0].package_condition+'/'+cs[0].car_condition,quantity=len(cs),query='Hot Wheels '+cs[0].product_code,active=ebay_url('Hot Wheels '+cs[0].product_code),sold=ebay_url('Hot Wheels '+cs[0].product_code,True)) for cs in groups.values()]

def research(lot,sku,raw):
    c=LocalCatalog(validate(lot)).get(sku);return prepare(raw,c.product_code,c)

def report(lot,sku,raw,selected,confirmed):
    c=LocalCatalog(validate(lot)).get(sku);r=reviewed(raw,c.product_code,c,selected,confirmed)
    return dict(schema='jarvis-unowned-lot-report-v1',identity=identity(c),sku=sku,raw=raw,selected=selected,review=r)

# Stage 4: replay source rows and revalidate identity at valuation time.
def valuation(lot,blobs,as_of,confirmed):
    if confirmed is not True:raise ValueError('Potwierdź roboczy scenariusz, nie automatyczną wycenę')
    cars=validate(lot);catalog=LocalCatalog(cars);sources=[]
    if len(blobs)>40:raise ValueError('Maks. 40 raportów')
    for blob in blobs:
        r=load(blob,1500000)
        if not isinstance(r,dict) or set(r)!={'schema','identity','sku','raw','selected','review'} or r['schema']!='jarvis-unowned-lot-report-v1':raise ValueError('Wymagany raport kolekcji przed zakupem')
        c=catalog.get(r['sku'])
        if identity(c)!=r['identity']:raise ValueError('Zmieniono wariant lub stan po badaniu')
        again=report(lot,c.sku,r['raw'],r['selected'],True)
        if again!=r:raise ValueError('Niespójny raport z tekstem źródłowym')
        sources.append(export_report(again['review']))
    if cars and sources:r=portfolio(catalog,[c.sku for c in cars],sources,as_of,True)
    else:
        from datetime import date
        date.fromisoformat(as_of)
        r=dict(rows=[dict(sku=c.sku,name=c.name,code=c.product_code,estimate=None,source_sku='',reason='Brak raportu') for c in cars],priced=0,total=len(cars),subtotal='0.00',as_of=as_of,verified=False,approved_for_pricing=False)
    unresolved=sum(x['status']=='unresolved' for x in lot['rows']);r.update(unresolved=unresolved,excluded=len(lot['rows'])-len(cars)-unresolved,complete=bool(cars) and r['priced']==len(cars) and unresolved==0,all_regions_reviewed=unresolved==0,physical_count_confirmed=False)
    return r

# Stage 5: use priced units only, conservative cheapest-first sale subset.
def forecast(lot,blobs,as_of,confirmed,costs,days,sell_percent,discount_percent):
    r=valuation(lot,blobs,as_of,confirmed);count(days);sell=dec(sell_percent);discount=dec(discount_percent)
    if sell>100 or discount>100:raise ValueError('Procent od 0 do 100')
    priced=sorted(Decimal(x['estimate']) for x in r['rows'] if x['estimate'] is not None)
    n=int((Decimal(len(priced))*sell/100).to_integral_value(rounding=ROUND_FLOOR));gross=[signed_round(v*(100-discount)/100) for v in priced[:n]]
    return dict(coverage=r,forecast=evaluate(costs,gross,days),assumed_sold=n,unpriced=r['total']-r['priced'],unresolved=r['unresolved'],verified=False)
