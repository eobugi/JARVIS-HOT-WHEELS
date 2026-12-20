"""Provisional collection planning from manually reviewed Product Research reports.
No network, no account, no write to comps. All source claims remain unverified.
"""
from datetime import date
from decimal import Decimal, InvalidOperation
from collections import defaultdict, Counter
from .product_research_clip import day, classify
from .product_research_review import fingerprint, rounded
from .market_match import screen
import json, re, csv, io


def scope(text):
    lines=[' '.join(l.split()) for l in text.splitlines() if l.strip()]
    result={'marketplace':'','query':'','period_start':'','period_end':''}
    # Header is not exported, only the search phrase and displayed dates.
    if 'Letzte 90 Tage' in lines:
        i=lines.index('Letzte 90 Tage')
        if i>=2 and lines[i-2]=='ebay.de':result.update(marketplace='ebay.de',query=lines[i-1])
    else:
        # Other time filters: accept a marketplace/query immediately after explicit label.
        try:
            i=lines.index('Angebots-Website:Marktplatz-Auswahl')
            if lines[i+1]=='ebay.de':result.update(marketplace='ebay.de',query=lines[i+2])
        except (ValueError,IndexError):pass
    end=lines.index('Letzter Verkauf am') if 'Letzter Verkauf am' in lines else len(lines)
    ranges=[]
    for line in lines[:end]:
        pair=re.split(r'\s+[-–—]\s+',line)
        if len(pair)==2:
            try:ranges.append(tuple(day(s).isoformat() for s in pair))
            except ValueError:pass
    if len(ranges)==1 and ranges[0][0]<=ranges[0][1]:result.update(period_start=ranges[0][0],period_end=ranges[0][1])
    return result


def amount(v):
    if not isinstance(v,str) or not re.fullmatch(r'\d{1,9}\.\d{2}',v):raise ValueError('Nieprawidłowa kwota raportu')
    return Decimal(v)


def read_report(blob,catalog,as_of):
    if not isinstance(blob,bytes) or len(blob)>400000:raise ValueError('Raport: limit 400 KB')
    r=json.loads(blob.decode('utf-8-sig'))
    if not isinstance(r,dict) or r.get('schema')!='product-research-reviewed-v1' or r.get('source')!='manual_product_research_clipboard':raise ValueError('Nieobsługiwany raport Produktrecherche')
    if not isinstance(r.get('sku'),str) or not r['sku']:raise ValueError('Raport bez przypisanego SKU')
    c=catalog.get(r['sku']); code=r.get('code','')
    reasons=[]
    if not isinstance(code,str) or not re.fullmatch('[A-Z0-9]{5}',code) or code!=c.product_code.upper():reasons.append('Brak zgodnego kodu Mattel w katalogu i raporcie')
    if c.confidence!='confirmed':reasons.append('Własny wariant lub stan niepotwierdzony')
    if r.get('buyer')!='Deutschland' or r.get('seller')!='Deutschland':reasons.append('Niepotwierdzony rynek DE')
    s=r.get('scope',{}); period=None
    if not isinstance(s,dict):raise ValueError('Nieprawidłowy zakres raportu')
    try:
        a,b=date.fromisoformat(s['period_start']),date.fromisoformat(s['period_end'])
        if not (a<=b<=as_of and (as_of-a).days<=90 and (as_of-b).days<=7 and s.get('marketplace')=='ebay.de' and isinstance(s.get('query'),str) and s['query'].strip()):raise ValueError()
        period=(a,b)
    except (ValueError,TypeError,KeyError):reasons.append('Brak aktualnego, jawnego zakresu do 90 dni (koniec do 7 dni temu)')
    rows=r.get('rows'); qty=0; revenue=Decimal(0); shipping=Decimal(0); ids=[]
    if not isinstance(rows,list) or not 1<=len(rows)<=200:raise ValueError('Raport musi zawierać 1 do 200 wierszy')
    for x in rows:
        if not isinstance(x,dict) or not isinstance(x.get('title'),str) or not 1<=len(x['title'])<=500:raise ValueError('Nieprawidłowy tytuł')
        n=x.get('quantity');p=amount(x.get('price'));rv=amount(x.get('revenue'));sh=amount(x.get('shipping'))
        if type(n) is not int or not 1<=n<=100000 or p<=0 or abs(p*n-rv)>Decimal('.005')*(n+1):raise ValueError('Niespójna liczba sztuk lub obrót')
        last=date.fromisoformat(x['last_sale'])
        if last>as_of or (as_of-last).days>90 or (period and not period[0]<=last<=period[1]):reasons.append('Data sprzedaży poza zakresem')
        if x.get('format') not in ('Festpreis','Auktion') or not isinstance(x.get('bids'),str) or not re.fullmatch(r'\d+|[-–—]',x['bids']):raise ValueError('Nieprawidłowy format sprzedaży')
        if classify(x['title'],code if isinstance(code,str) else '').startswith(('Przeróbka','Możliwy zestaw')) or screen(c,x['title'])['status']=='reject' or x.get('blocked') is True:reasons.append('Wiersz niezgodny z wariantem lub stanem')
        ids.append(fingerprint(x));qty+=n;revenue+=rv;shipping+=sh*n
    if len(set(ids))!=len(ids):reasons.append('Powtórzone wiersze')
    # Aggregates do not prove independent sales. Threshold is reviewed rows, not independent IDs.
    if len(rows)<2:reasons.append('Tylko jeden wiersz porównawczy')
    mean=rounded(revenue/qty)
    if r.get('weighted_mean_item_eur')!=mean or r.get('quantity')!=qty:raise ValueError('Niespójne podsumowanie raportu')
    return dict(sku=c.sku,match_key=c.match_key() if c.confidence=='confirmed' else None,code=code,mean=mean,shipping=rounded(shipping/qty),qty=qty,rows=len(rows),fingerprints=ids,reasons=list(dict.fromkeys(reasons)))


def portfolio(catalog,skus,blobs,as_of,confirmed):
    if confirmed is not True:raise ValueError('Potwierdź użycie ręcznie sprawdzonych raportów do scenariusza')
    end=date.fromisoformat(as_of)
    if not 1<=len(skus)<=1000 or len(skus)!=len(set(skus)):raise ValueError('1 do 1000 unikalnych SKU')
    if not 1<=len(blobs)<=100:raise ValueError('1 do 100 raportów')
    cars=[catalog.get(sku) for sku in skus]; reports=[read_report(b,catalog,end) for b in blobs]
    grouped=defaultdict(list); seen=Counter(i for r in reports for i in set(r['fingerprints']))
    for r in reports:
        if r['match_key'] is not None:grouped[r['match_key']].append(r)
    results=[]; subtotal=Decimal(0)
    for c in cars:
        candidates=grouped.get(c.match_key(),[]) if c.confidence=='confirmed' else []
        reasons=[]; mean=None; src=''
        if len(candidates)>1:reasons.append('Kilka raportów jednego wariantu; pozostaw jeden, nie sumuj sprzedaży')
        elif not candidates:
            local=[r for r in reports if r['sku']==c.sku]
            reasons.extend([x for r in local for x in r['reasons']] or ['Brak raportu dla potwierdzonego wariantu i stanu'])
        else:
            r=candidates[0];reasons.extend(r['reasons'])
            if any(seen[i]>1 for i in r['fingerprints']):reasons.append('Te same dane w kilku raportach; usuń nakładające się raporty')
            if not reasons:mean=r['mean'];src=r['sku'];subtotal+=Decimal(mean)
        results.append(dict(sku=c.sku,name=c.name,code=c.product_code,estimate=mean,source_sku=src,reason='; '.join(dict.fromkeys(reasons))))
    priced=sum(r['estimate'] is not None for r in results)
    return dict(rows=results,priced=priced,total=len(cars),subtotal=rounded(subtotal),complete=priced==len(cars),verified=False,approved_for_pricing=False,as_of=as_of,report_count=len(reports))


def export_csv(r):
    def safe(s):
        s=str(s or '')
        return "'"+s if s.lstrip().startswith(('=','+','-','@')) or s.startswith(('\t','\r','\n')) else s
    f=io.StringIO();w=csv.writer(f,delimiter=';');w.writerow(['SKU','Model','Kod Mattel','Szacunek EUR (niezweryfikowany)','SKU raportu','Braki','Stan na dzień'])
    for x in r['rows']:w.writerow([safe(x[k]) for k in ('sku','name','code','estimate','source_sku','reason')]+[r['as_of']])
    return f.getvalue().encode('utf-8-sig')
