"""Offline Browse response preview. No HTTP client, credentials, or persistent API data."""
from __future__ import annotations
from dataclasses import dataclass,asdict
from datetime import datetime
from urllib.parse import urlencode,urlsplit,parse_qs
from decimal import Decimal
import json,re
from .profit import money,count,signed_round,Costs
from .partial_profit import forecast

BASE='https://api.ebay.com/buy/browse/v1/item_summary/search'
MARKET='EBAY_DE'
MODES={'fixed':'FIXED_PRICE','auction':'AUCTION','both':'FIXED_PRICE|AUCTION'}

def request_spec(query, maximum='', mode='fixed', limit=50, offset=0):
    if not isinstance(query,str) or not 1<=len(query.strip())<=100 or any(ord(c)<32 for c in query): raise ValueError('Fraza: 1 do 100 znaków')
    if mode not in MODES or type(limit) is not int or not 1<=limit<=100 or type(offset) is not int or offset<0 or offset%limit or offset+limit>10000: raise ValueError('Tryb lub strona wyszukiwania')
    filters=['itemLocationCountry:DE','deliveryCountry:DE','buyingOptions:{'+MODES[mode]+'}']
    if maximum!='': filters.extend(['price:[..'+str(money(maximum))+']','priceCurrency:EUR'])
    params={'q':query.strip(),'filter':','.join(filters),'sort':'newlyListed','limit':limit,'offset':offset}
    return {'method':'GET','url':BASE+'?'+urlencode(params),'headers':{'X-EBAY-C-MARKETPLACE-ID':MARKET,'Accept':'application/json'},'authorization_required':'application access token; not supplied','execution':'DISABLED','page_limit':limit,'page_offset':offset,'mode':mode}

def timestamp(v):
    if not isinstance(v,str) or len(v)>40: raise ValueError('Znacznik czasu ISO z offsetem')
    t=datetime.fromisoformat(v.replace('Z','+00:00'))
    if t.utcoffset() is None: raise ValueError('Wymagana strefa czasowa')
    return t

def amount(obj):
    if not isinstance(obj,dict) or obj.get('currency')!='EUR' or not isinstance(obj.get('value'),str): raise ValueError('Kwota EUR wymagana')
    return str(money(obj['value']))

def direct_link(url,item_id):
    if not isinstance(url,str): raise ValueError('Link eBay.de')
    p=urlsplit(url); parts=p.path.strip('/').split('/')
    if p.scheme!='https' or p.netloc not in ('www.ebay.de','ebay.de') or len(parts) not in (2,3) or parts[0]!='itm' or parts[-1]!=item_id.split('|')[1]: raise ValueError('Link niezgodny z ID')
    # Preserve variant identity in canonical URL; do not retain tracking or personal query parameters.
    legacy,variant=item_id.split('|')[1:]
    return 'https://www.ebay.de/itm/'+legacy+('?' + urlencode({'var':variant}) if variant!='0' else '')

def _pairs(pairs):
    d={}
    for k,v in pairs:
        if k in d: raise ValueError('Powtórzony klucz JSON')
        d[k]=v
    return d

def _invalid_constant(v): raise ValueError('Nieprawidłowy JSON')

@dataclass(frozen=True)
class Offer:
    item_id:str
    title:str
    url:str
    kind:str
    asking:str|None
    bid:str|None
    shipping:str|None
    country:str
    def total(self):
        if self.asking is None or self.shipping is None:return None
        return str(money(self.asking)+money(self.shipping))

@dataclass(frozen=True)
class Snapshot:
    query_url:str
    observed_at:str
    source:str
    offers:tuple
    rejected:tuple
    total_reported:int


def normalize(row):
    if not isinstance(row,dict):raise ValueError('Wiersz nie jest obiektem')
    i=row.get('itemId',''); title=row.get('title','')
    if not isinstance(i,str) or not re.fullmatch(r'v1\|[0-9]{1,20}\|[0-9]{1,20}',i):raise ValueError('ID Browse')
    if not isinstance(title,str) or not 1<=len(title.strip())<=300 or any(ord(c)<32 for c in title):raise ValueError('Tytuł')
    loc=row.get('itemLocation',{})
    if not isinstance(loc,dict) or loc.get('country')!='DE' or row.get('listingMarketplaceId',MARKET)!=MARKET:raise ValueError('Poza zakresem DE')
    opts=row.get('buyingOptions',[])
    if not isinstance(opts,list) or not all(isinstance(x,str) for x in opts) or not set(opts)&{'FIXED_PRICE','AUCTION'}:raise ValueError('Nieznany format oferty')
    fixed='FIXED_PRICE' in opts;auction='AUCTION' in opts
    asking=amount(row.get('price')) if fixed else None
    bid=amount(row['currentBidPrice']) if auction and 'currentBidPrice' in row else None
    # An ambiguous shipping amount must not become free shipping.
    shipping=None; options=row.get('shippingOptions',[])
    if isinstance(options,list) and len(options)==1 and isinstance(options[0],dict) and options[0].get('shippingCostType')in ('FIXED','FIXED_PRICE'):
        try: shipping=amount(options[0].get('shippingCost'))
        except ValueError: pass
    return Offer(i,title.strip(),direct_link(row.get('itemWebUrl'),i),'mixed' if fixed and auction else 'fixed' if fixed else 'auction',asking,bid,shipping,'DE')

def snapshot(text, spec, observed_at, source='synthetic'):
    if source not in ('synthetic','authorized_unverified'):raise ValueError('Źródło odpowiedzi')
    timestamp(observed_at)
    if not isinstance(text,str) or len(text.encode('utf-8'))>2_000_000:raise ValueError('Limit 2 MB odpowiedzi')
    try: data=json.loads(text,object_pairs_hook=_pairs,parse_constant=_invalid_constant)
    except (RecursionError,ValueError):raise ValueError('Nieprawidłowa odpowiedź JSON') from None
    if not isinstance(data,dict) or data.get('errors') or 'total' not in data:raise ValueError('Odpowiedź błędna lub bez total')
    total=data['total']; rows=data.get('itemSummaries',[])
    if type(total) is not int or total<0 or not isinstance(rows,list) or len(rows)>100 or total<len(rows) or (total>0 and not rows):raise ValueError('Niespójna strona wyników')
    if len(rows)>spec['page_limit'] or any(k in data and (type(data[k]) is not int or data[k]!=spec['page_'+k]) for k in ('limit','offset')):raise ValueError('Strona odpowiedzi niezgodna ze specyfikacją')
    offers=[]; rejected=[]; seen=set(); duplicates=set()
    for index,row in enumerate(rows):
        try:
            o=normalize(row)
            if o.item_id in seen:
                duplicates.add(o.item_id);raise ValueError('Duplikat ID')
            if spec['mode']!='both' and o.kind not in (spec['mode'],'mixed'):raise ValueError('Format niezgodny z żądaniem')
            seen.add(o.item_id);offers.append(o)
        except (ValueError,TypeError,KeyError):rejected.append({'row':index+1,'reason':'Nieprawidłowe, poza zakresem lub powtórzone dane'})
    return Snapshot(spec['url'],observed_at,source,tuple(o for o in offers if o.item_id not in duplicates),tuple(rejected),total)

def changes(old,new):
    if old.query_url!=new.query_url or old.source!=new.source or timestamp(new.observed_at)<=timestamp(old.observed_at):raise ValueError('Porównaj tę samą stronę, źródło i późniejszy czas')
    a={o.item_id:o for o in old.offers};b={o.item_id:o for o in new.offers}; movement=[]
    for i in sorted(a.keys()&b.keys()):
        x,y=a[i],b[i]
        if x.kind==y.kind=='fixed' and x.asking!=y.asking:
            movement.append({'item_id':i,'old_eur':x.asking,'new_eur':y.asking,'delta_eur':str(money(y.asking)-money(x.asking))})
    return {'new_in_page':sorted(b.keys()-a.keys()),'absent_from_page':sorted(a.keys()-b.keys()),'asking_price_changes':movement,'rejected_old':len(old.rejected),'rejected_new':len(new.rejected),'sale_inference':False,'scope':'Same result page only; absence is not evidence of sale or ending.'}

def lot_preview(offer, quantity, inbound, expected_gross, fee_percent, packing, other, fee_fixed, outbound, target, days):
    if offer.kind!='fixed' or offer.asking is None:raise ValueError('Prognoza tylko dla oferty stałocenowej')
    count(quantity);count(days)
    if quantity>1000:raise ValueError('Limit 1000 sztuk w prognozie')
    costs=Costs(offer.asking,inbound,other,fee_percent,fee_fixed,packing,outbound,target)
    out=forecast(costs,quantity,sorted(set([0,quantity//4,quantity//2,quantity*3//4,quantity])),expected_gross,days)
    return {'asking_eur':offer.asking,'inbound_user_eur':str(costs.inbound),'unit_acquisition_eur':str(signed_round((costs.purchase+costs.inbound+costs.other)/quantity)),'forecast':out,'source_url':offer.url,'manual_assumptions':True,'writes_to_inventory':False}
