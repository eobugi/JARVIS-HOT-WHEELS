"""Review user-supplied visible eBay sold cards; not verified comp records or a fetcher."""
import re
from statistics import median
from .search import iso
from .profit import money,signed_round
from .market_match import screen
MONTHS={'jan':1,'feb':2,'mar':3,'apr':4,'mai':5,'jun':6,'jul':7,'aug':8,'sep':9,'okt':10,'nov':11,'dez':12}
DATE=re.compile(r'^Verkauft\s+(\d{1,2})\.\s*([A-Za-zÄä]+)\.?\s+(\d{4})\s*$',re.I)
PRICE=re.compile(r'^EUR\s+([0-9.]+,[0-9]{2})\s*$',re.I)
SHIPPING=re.compile(r'^\+\s*EUR\s+([0-9.]+,[0-9]{2})\s+(?:Lieferung|Versand)',re.I)
def amount(s):return money(s.replace('.','').replace(',','.'))
def review(car,text,as_of):
    if not isinstance(text,str) or len(text.encode())>200000:raise ValueError('Limit tekstu 200 KB')
    today=iso(as_of); rows=[];block=[]
    def consume(b):
        if not b:return
        m=DATE.fullmatch(b[0]); day,mon,year=m.groups(); month=MONTHS.get(mon.lower()[:3]);
        if month is None:raise ValueError('Nieznany miesiąc')
        date=iso(f'{year}-{month:02d}-{int(day):02d}')
        if date>today:raise ValueError('Data przyszła')
        title=b[1] if len(b)>1 else ''
        if not title:return
        prices=[PRICE.fullmatch(l) for l in b]; prices=[x.group(1) for x in prices if x]
        if len(prices)!=1:return
        price=amount(prices[0]); accepted=any('preisvorschlag akzeptiert' in x.casefold() for x in b)
        fixed=any(x.casefold()=='sofort-kaufen' for x in b)
        ship=[SHIPPING.match(x) for x in b];ship=[amount(x.group(1)) for x in ship if x]
        countries={'deutschland','vereinigte staaten von amerika','vereinigte staaten','malaysia','frankreich','italien','spanien','österreich','polen','niederlande','belgien','schweiz','vereinigtes königreich','kanada','japan','china','australien','tschechien'}
        origins=[x[4:].strip().casefold() for x in b if x.casefold().startswith('aus ') and x[4:].strip().casefold() in countries]
        region='domestic' if origins and set(origins)=={'deutschland'} else 'foreign' if origins and 'deutschland' not in origins else 'unknown'
        if not ship and any(x.casefold() in ('gratis lieferung','kostenloser versand','kostenlose lieferung') for x in b):ship=[money('0')]
        result=screen(car,title)
        rows.append(dict(title=title,date=date.isoformat(),displayed_eur=str(price),sale_price_eur=str(price) if fixed and not accepted else None,shipping_eur=str(ship[0]) if len(ship)==1 else None,region=region,match=result['status'],reason='Akceptowana propozycja; kwota nieznana' if accepted else 'Widoczna cena, wymaga potwierdzenia źródła i wariantu',verified=False))
    for l in text.splitlines():
        l=l.strip()
        if DATE.fullmatch(l):
            consume(block);block=[l]
        elif block and l:block.append(l)
    consume(block)
    if not rows:raise ValueError('Brak czytelnych kart sprzedaży. Wklej tekst od wiersza Verkauft z pełną datą.')
    # No median across unverified variants or missing IDs; this is only an evidence review.
    seen=set()
    for r in rows:
        key=(r['title'].casefold(),r['date'],r['displayed_eur'],r['shipping_eur'],r['region'])
        r['possible_duplicate']=key in seen
        if r['possible_duplicate']:r['reason']+='; możliwa powtórzona karta, bez ID nie można potwierdzić odrębnej sprzedaży'
        seen.add(key)
    return rows


def summarize_review(rows):
    """Counts of visible non-rejected cards by explicit region; no market valuation."""
    out={k:dict(cards=0,visible=0,unknown=0,duplicates=0,rejected=0) for k in ('domestic','foreign','unknown')}
    for r in rows:
        t=out[r['region']];t['cards']+=1
        if r['match']=='reject':t['rejected']+=1
        elif r['possible_duplicate']:t['duplicates']+=1
        elif r['sale_price_eur'] is None:t['unknown']+=1
        else:t['visible']+=1
    return out
