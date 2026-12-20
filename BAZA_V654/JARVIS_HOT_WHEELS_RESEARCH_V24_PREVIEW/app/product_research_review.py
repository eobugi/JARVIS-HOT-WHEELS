"""Local review of manually copied eBay Product Research tables.
Rows are aggregates, not independent listing-level evidence. Never publish or write comps.
"""
from collections import Counter
from decimal import Decimal, ROUND_HALF_UP
from hashlib import sha256
import json,re
from .product_research_clip import parse
from .market_match import screen,contains

def rounded(v):
    return str(v.quantize(Decimal('.01'),rounding=ROUND_HALF_UP))

def fingerprint(row):
    return sha256(json.dumps([row[k] for k in ('title','price','shipping','quantity','revenue','format','last_sale','bids')],ensure_ascii=False,separators=(',',':')).encode()).hexdigest()

def prepare(text,code='',car=None):
    code=code.strip().upper()
    if car and car.product_code:
        if code and code!=car.product_code.upper(): raise ValueError('Kod sprzeczny z katalogiem')
        code=car.product_code.upper()
    r=parse(text,code)
    counts=Counter(fingerprint(x) for x in r['rows'])
    for i,x in enumerate(r['rows'],1):
        title=x['title']; reasons=[]
        codes=set(re.findall(r'(?<![A-Z0-9])[A-Z]{3}[0-9]{2}(?![A-Z0-9])',title.upper()))
        if x['assessment'].startswith(('Przeróbka','Możliwy zestaw')): reasons.append(x['assessment'])
        if any(contains(title,t) for t in ('umgebaut','wheel swap','custom wheels','repaint','zur auswahl','wahl','multipack','2x','3x','lot of')): reasons.append('Możliwa przeróbka lub oferta wielosztukowa')
        if code and codes and codes!={code}: reasons.append('Inny lub dodatkowy kod Mattel')
        if counts[fingerprint(x)]>1: reasons.append('Powtórzony wiersz; nie licz żadnej kopii bez dodatkowego dowodu')
        if abs(Decimal(x['price'])*x['quantity']-Decimal(x['revenue']))>Decimal('.005')*(x['quantity']+1): reasons.append('Niespójność średniej ceny i obrotu')
        if car:
            match=screen(car,title)
            if match['status']=='reject':reasons.extend(match['reasons'])
        x.update(index=i,blocked=bool(reasons),reasons=reasons,code_in_title=bool(code and codes=={code}))
    r['code']=code;r['sku']=car.sku if car else '';r['germany_only']=r['buyer']==r['seller']=='Deutschland'
    r['selectable']=sum(not x['blocked'] for x in r['rows'])
    return r

def reviewed(text,code,car,selected,confirmed):
    if confirmed is not True:raise ValueError('Potwierdź zgodność wariantu, stanu i ceny wybranych wierszy')
    r=prepare(text,code,car)
    if not selected or len(selected)>len(r['rows']) or len(set(selected))!=len(selected):raise ValueError('Wybierz niepowtarzające się wiersze')
    if any(not isinstance(i,str) or not re.fullmatch(r'[1-9][0-9]*',i) or int(i)>len(r['rows']) for i in selected):raise ValueError('Nieznany wiersz')
    rows=[r['rows'][int(i)-1] for i in selected]
    if any(x['blocked'] for x in rows):raise ValueError('Wykluczono wiersz; niczego nie zapisano')
    qty=sum(x['quantity'] for x in rows)
    revenue=sum((Decimal(x['revenue']) for x in rows),Decimal(0))
    shipping=sum((Decimal(x['shipping'])*x['quantity'] for x in rows),Decimal(0))
    # No claim of individual sale prices, because per-listing averages can aggregate sales.
    from .research_portfolio import scope
    return dict(scope=scope(text),schema='product-research-reviewed-v1',source='manual_product_research_clipboard',sku=r['sku'],code=r['code'],buyer=r['buyer'],seller=r['seller'],germany_only=r['germany_only'],page=r['page'],rows=rows,row_count=len(rows),quantity=qty,weighted_mean_item_eur=rounded(revenue/qty),weighted_mean_shipping_eur=rounded(shipping/qty),min_row_mean_eur=str(min(Decimal(x['price']) for x in rows)),max_row_mean_eur=str(max(Decimal(x['price']) for x in rows)),independent_listing_ids=False,verified=False,approved_for_pricing=False,warning='Ręcznie wybrane agregaty. Brak ID ofert, brak dowodu niezależności transakcji; nie jest automatyczną wyceną ani medianą pojedynczych sprzedaży.')

def export_report(report):
    return (json.dumps(report,ensure_ascii=False,indent=2)+'\n').encode('utf-8')
