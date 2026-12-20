"""EBAY73: convert explicitly selected fixed-price observations to active evidence only."""
import csv,io
from . import browser_capture,market_match

def prepare(catalog,sku,text,as_of,selected,note):
    car=catalog.get(sku)
    if not isinstance(selected,list) or not selected or len(selected)>200 or len(set(selected))!=len(selected):raise ValueError('Wybierz 1 do 200 różnych ofert')
    if not isinstance(note,str) or not note.strip() or len(note)>500:raise ValueError('Podaj uwagi potwierdzające źródło i stan')
    rows={r['id']:r for r in browser_capture.parse(text,as_of,car)}
    out=io.StringIO(newline='');w=csv.DictWriter(out,fieldnames=market_match.HEADER,delimiter=';');w.writeheader()
    for key in selected:
        r=rows.get(key)
        if not r or r['kind']!='fixed' or r['total'] is None or r['match']['status']!='candidate' or car.confidence!='confirmed':raise ValueError('Oferta niekwalifikowana: '+str(key))
        w.writerow(dict(sku=sku,url=r['url'],title=r['title'],kind='active',price=r['price'],shipping=r['shipping'],date=r['date'],evidence='manual_listing',note=note.strip()))
    return out.getvalue()

def store(comps,sku,text,as_of,selected,note,confirmed):
    if confirmed is not True:raise ValueError('Potwierdź każdą ofertę, wariant, stan, walutę i cenę')
    packet=prepare(comps.catalog,sku,text,as_of,selected,note)
    return market_match.approved_import(comps,packet,as_of,True)
