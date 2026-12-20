"""EBAY16: one atomic collection intake, individual SKU, no inferred identity."""
import csv, io, json, uuid
from dataclasses import asdict
from .catalog import Car
from .stock import label,cents
from .search import iso

HEADER=('quantity','name','source','casting','manufacturer','series','year','product_code','variant','color','package_condition','car_condition')
def parse(text):
    if len(text)>2_000_000: raise ValueError('Za duży import')
    reader=csv.DictReader(io.StringIO(text.lstrip('\ufeff')),delimiter=';')
    if tuple(reader.fieldnames or [])!=HEADER: raise ValueError('Nieprawidłowy nagłówek CSV')
    result=[]
    for i,r in enumerate(reader,2):
        if None in r or any(v is None for v in r.values()): raise ValueError(f'Nieprawidłowy wiersz {i}')
        qty=int(r.pop('quantity')); r={k:v.strip() for k,v in r.items()}
        if not 1<=qty<=1000 or len(result)+qty>1000: raise ValueError('Maksymalnie 1000 sztuk w partii')
        for _ in range(qty): result.append(Car(sku='HW-'+uuid.uuid4().hex.upper(),photos=(),confidence='unknown',**r))
    if not result: raise ValueError('Brak sztuk')
    return result

def receive(stock,text,lot_id,source,purchased_on,purchase,inbound,other,expected,confirmed):
    if confirmed is not True: raise ValueError('Potwierdź rzeczywisty zakup i liczbę sztuk')
    label(lot_id);label(source);iso(purchased_on)
    cars=parse(text)
    if type(expected) is not int or len(cars)!=expected: raise ValueError('Liczba sztuk niezgodna z deklaracją')
    total=sum(map(cents,(purchase,inbound,other))); base,rem=divmod(total,len(cars)); db=stock.db
    with db:
        db.execute('BEGIN IMMEDIATE')
        db.execute('INSERT INTO purchases VALUES (?,?,?,?)',(lot_id,source,purchased_on,total))
        db.executemany('INSERT INTO cars VALUES (?,?)',[(c.sku,json.dumps(asdict(c),ensure_ascii=False)) for c in cars])
        db.executemany("INSERT INTO units VALUES (?,?,?,'stock',NULL,NULL)",[(c.sku,lot_id,base+(i<rem)) for i,c in enumerate(sorted(cars,key=lambda c:c.sku))])
    return {'lot_id':lot_id,'quantity':len(cars),'total_cents':total,'confirmed_identity':0}
