"""EBAY51/54: conservative title screening and explicit human-reviewed evidence.
Never fetch listings or infer sold price from a title. No auto approval.
"""
import csv,io,re,unicodedata
from hashlib import sha256
from urllib.parse import urlsplit,parse_qs
from .search import valid_source,iso,listing_key
from .profit import money
from .comps import Comp

COLORS={'white':('white','weiss'),'blue':('blue','blau'),'red':('red','rot'),'black':('black','schwarz'),'gold':('gold','golden'),'silver':('silver','silber'),'green':('green','grun'),'yellow':('yellow','gelb'),'orange':('orange',),'purple':('purple','lila','violett')}
def norm(s):
    return ' '.join(re.findall(r'[a-z0-9]+',unicodedata.normalize('NFKD',s.casefold().replace('ß','ss')).encode('ascii','ignore').decode()))
def contains(text,phrase):
    p=norm(phrase);return bool(p) and ' '+p+' ' in ' '+norm(text)+' '
def model_tokens(casting):
    return [t for t in norm(casting).split() if t not in ('custom','version') and not re.fullmatch(r'\d{2}',t)]
def screen(car,title):
    if not isinstance(title,str) or not 1<=len(title)<=500:raise ValueError('Tytuł: 1 do 500 znaków')
    n=norm(title); t=set(n.split()); need=model_tokens(car.casting or car.name)
    model=bool(need) and all(x in t for x in need)
    code=contains(title,car.product_code); series=contains(title,car.series)
    color_key=next((k for k,vs in COLORS.items() if norm(car.color) in vs),None)
    color=bool(color_key and any(contains(title,v) for v in COLORS[color_key]))
    other=[k for k,vs in COLORS.items() if color_key and k!=color_key and any(contains(title,v) for v in vs)]
    # Custom in official casting name is not a custom modification.
    rejects=[]; cautions=[]
    if not model:rejects.append('Brak zgodności pełnej nazwy modelu')
    if other and not color:rejects.append('Inny kolor w tytule')
    if any(contains(title,x) for x in ('zur auswahl','auswahl','pick your','konvolut','sammlung','multipack','2er set','2x','3x','lot of','custom wheels','wheel swap','umgebaut','repaint','prototype','prototyp')):rejects.append('Zestaw, wybór wariantu lub modyfikacja')
    for x in ('super treasure hunt','sth','treasure hunt','chase','premium'):
        if contains(title,x) and not contains(car.series+' '+car.variant,x):rejects.append('Inna linia lub możliwy rzadki wariant: '+x)
    # Explicit other lines seen in actual Chevy search; no automatic approval.
    for x in ('flying tiger','collectors nationals','redliners','reverse rake','legends tour','50 favorites','convention','rlc','ra customs'):
        if contains(title,x) and not contains(car.series+' '+car.variant,x):rejects.append('Inna oznaczona linia: '+x)
    if re.search(r'\b(?:[2-9]|[1-9][0-9]+)\s*x\b',n):rejects.append('Możliwy zestaw wielu sztuk')
    codes=set(re.findall(r'\b[a-z]{3}[0-9]{2}\b',n))
    if car.product_code and codes and codes!={car.product_code.casefold()}:rejects.append('Inny lub dodatkowy kod produktu')
    if car.package_condition=='sealed' and any(contains(title,x) for x in ('lose','loose','ohne ovp','unverpackt','geoffnet')):rejects.append('Stan opakowania niezgodny')
    # code must not override model mismatch, and missing information stays missing.
    ordinal=re.match(r'^(\d+/\d+)\b',car.variant)
    mentioned=set(re.findall(r'(?<!\d)\d{1,2}/(?:5|10|12)(?!\d)',title))
    if ordinal and mentioned and mentioned!={ordinal.group(1)}:rejects.append('Inny numer w podserii')
    if not code and not (series and color):cautions.append('Brak kodu lub połączenia serii i koloru')
    if other and color:cautions.append('Wiele kolorów; sprawdź zdjęcie')
    if car.confidence!='confirmed':cautions.append('Własny egzemplarz jeszcze niepotwierdzony')
    return dict(status='reject' if rejects else 'candidate' if model and (code or (series and color)) and not (other and color) else 'review',model=model,code=code,series=series,color=color,reasons=rejects+cautions,automatic_approval=False)

def canonical_item(url):
    valid_source(url);p=urlsplit(url);key=listing_key(url)
    if not key or not re.fullmatch(r'[0-9]{9,15}',key) or 'var' in parse_qs(p.query,keep_blank_values=True):raise ValueError('Wymagany bezpośredni link do pojedynczej oferty bez wyboru wariantu')
    return 'https://www.ebay.de/itm/'+key,key

HEADER=('sku','url','title','kind','price','shipping','date','evidence','note')
KINDS=('active','auction','sold','sold_price_unknown','ended_unsold','unavailable')
EVIDENCE=('manual_listing','manual_product_research','authorized_export')
def batch_preview(catalog,text,as_of):
    if not isinstance(text,str) or len(text)>300000:raise ValueError('Za duża partia')
    end=iso(as_of);r=csv.DictReader(io.StringIO(text.lstrip('\ufeff')),delimiter=';');out=[];seen=set()
    if tuple(r.fieldnames or [])!=HEADER:raise ValueError('Niezgodny nagłówek CSV')
    for row in r:
        if len(out)>=200 or None in row or any(v is None or len(v)>2000 for v in row.values()):raise ValueError('Nieprawidłowy wiersz lub limit 200')
        x={k:v.strip() for k,v in row.items()};url,key=canonical_item(x['url']);x['url']=url
        if (key,x['kind']) in seen:raise ValueError('Powtórzona oferta w partii')
        seen.add((key,x['kind']))
        if x['kind'] not in KINDS or x['evidence'] not in EVIDENCE or iso(x['date'])>end or not x['note']:raise ValueError('Nieprawidłowy rodzaj, data lub dowód')
        if x['kind'] in ('sold_price_unknown','unavailable'):
            if x['price'] or x['shipping']:raise ValueError('Nieznana cena musi być pusta')
        else:
            if not x['price']:raise ValueError('Brak ceny')
            x['price']=str(money(x['price']))
            if x['shipping']:x['shipping']=str(money(x['shipping']))
        if x['kind']=='sold' and x['evidence']=='manual_listing':raise ValueError('Sam tytuł lub status sprzedany nie potwierdza ceny sprzedaży')
        car=catalog.get(x['sku']);match=screen(car,x['title']);eligible=match['status']=='candidate' and car.confidence=='confirmed' and x['kind'] in ('active','sold','sold_price_unknown','ended_unsold') and (x['kind']=='sold_price_unknown' or bool(x['shipping']))
        out.append(dict(row=x,id=key,match=match,eligible=eligible))
    if not out:raise ValueError('Brak danych')
    return out

def approved_import(comps,text,as_of,confirmed):
    if confirmed is not True:raise ValueError('Potwierdź dokładny wariant, stan, rzeczywiste źródło i cenę każdego wiersza')
    rows=batch_preview(comps.catalog,text,as_of)
    if any(not x['eligible'] for x in rows):raise ValueError('Usuń wiersze z blokadami; żadnych zmian nie zapisano')
    results=[]
    for x in rows:
        r=x['row'];car=comps.catalog.get(r['sku']);rid='RESEARCH-'+sha256((x['id']+'|'+r['kind']).encode()).hexdigest()[:24]
        results.append(Comp(rid,car.sku,car.match_key(),r['kind'],r['price'],r['shipping'],'EUR',r['date'],r['url'],r['evidence'],r['title']+' | '+r['note']))
    comps.add_many(results);return len(results)
