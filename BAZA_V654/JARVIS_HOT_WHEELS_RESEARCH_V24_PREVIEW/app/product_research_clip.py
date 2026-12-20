"""Read-only parser for manually pasted German Seller Hub sold research tables."""
import re
from datetime import date
from decimal import Decimal, ROUND_HALF_UP

MONEY=re.compile(r'([0-9]+(?:\.[0-9]{3})*,[0-9]{2})\s*€')
MONTHS={'jan':1,'feb':2,'mär':3,'apr':4,'mai':5,'jun':6,'jul':7,'aug':8,'sep':9,'okt':10,'nov':11,'dez':12}

def cash(s):
    m=MONEY.fullmatch(s)
    if not m: raise ValueError('Nieczytelna kwota: '+s[:60])
    return Decimal(m[1].replace('.','').replace(',','.'))

def day(s):
    m=re.fullmatch(r'(\d{1,2})\.\s+([^\s.]+)\.?\s+(\d{4})',s)
    if not m or m[2].lower()[:3] not in MONTHS: raise ValueError('Nieczytelna data sprzedaży')
    return date(int(m[3]),MONTHS[m[2].lower()[:3]],int(m[1]))

def classify(title,code):
    if re.search(r'\b(umbau|customized|modified|umbauten)\b',title,re.I):return 'Przeróbka: wyklucz z porównania fabrycznego'
    if re.search(r'\b(set|lot|konvolut|sammlung|bundle|paket)\b',title,re.I):return 'Możliwy zestaw: sprawdź liczbę sztuk'
    if code and re.search(r'(?<![A-Z0-9])'+re.escape(code)+r'(?![A-Z0-9])',title,re.I):return 'Kod zgodny w tytule; sprawdź zdjęcie i stan'
    return 'Sprawdź wariant i stan'

def parse(text, code=''):
    if not isinstance(text,str) or len(text.encode())>400000:raise ValueError('Limit tekstu 400 KB')
    code=code.strip().upper()
    if code and not re.fullmatch(r'[A-Z0-9]{5}',code):raise ValueError('Kod Mattel: pięć znaków')
    lines=[' '.join(l.split()) for l in text.splitlines() if l.strip()]
    try:
        start=lines.index('Letzter Verkauf am')+1
    except ValueError:raise ValueError('Brak nagłówka tabeli sprzedanych Produktrecherche')
    if 'Insgesamt verkauft' not in lines[:start] or 'Durchschn. Verkaufspreis' not in lines[:start]:raise ValueError('Brak wymaganych kolumn')
    end=next((i for i in range(start,len(lines)) if re.fullmatch(r'Seite\s+\d+',lines[i])),None)
    if end is None:raise ValueError('Brak stopki strony; skopiuj całą stronę')
    rows=[]; seen=set(); i=start
    while i<end:
        b=lines[i:i+11]
        if len(b)!=11 or b[1]!=', Vorschau des Bildes anzeigen' or b[0]!=b[2] or b[3]!='Bearbeiten':raise ValueError('Niepełny lub zmieniony wiersz tabeli '+str(len(rows)+1))
        # title, preview, title, action, avg sale, format, avg shipping, free %, qty, revenue, bids, date
        b=lines[i:i+12]
        if len(b)!=12 or i+12>end:raise ValueError('Niepełny wiersz sprzedaży')
        if b[5] not in ('Auktion','Festpreis') or not re.fullmatch(r'\d+% Kostenloser Versand',b[7]) or not re.fullmatch(r'[1-9]\d*',b[8]) or not re.fullmatch(r'\d+|[-–—]',b[10]):raise ValueError('Nieczytelne kolumny sprzedaży')
        price,ship,revenue=cash(b[4]),cash(b[6]),cash(b[9]); qty=int(b[8]); last=day(b[11]); title=b[0]
        key=(title.casefold(),str(price),str(ship),qty,str(revenue),last,b[5],b[10]); duplicate=key in seen;seen.add(key)
        rows.append(dict(title=title,price=str(price),shipping=str(ship),quantity=qty,revenue=str(revenue),format=b[5],last_sale=last.isoformat(),bids=b[10],assessment=classify(title,code),possible_duplicate=duplicate))
        i+=12
    if not rows:raise ValueError('Brak wierszy')
    def location(label):
        matches=[l[len(label):] for l in lines[:start] if l.startswith(label)]
        return matches[0] if len(matches)==1 else 'Niepotwierdzony'
    qty=sum(r['quantity'] for r in rows)
    total=sum((Decimal(r['revenue']) for r in rows),Decimal(0))
    avg=(total/qty).quantize(Decimal('.01'),rounding=ROUND_HALF_UP)
    return dict(buyer=location('Land des Käufers - '),seller=location('Land des Verkäufers - '),page=lines[end],rows=rows,quantity=qty,revenue=str(total),page_average=str(avg),verified=False)
