"""Explicit, bounded read-only Browse adapter. No network on import or in local UI.
Production is gated on approval for the specific use case. No persistence of API data.
"""
from datetime import datetime, timezone
from urllib.request import Request, build_opener, HTTPRedirectHandler, ProxyHandler
from urllib.error import HTTPError, URLError

from . import browse_preview as bp
from .collection_finder import PROFILES
from .profit import money, signed_round
from .lot_screen import quantity_hint

MAX_BYTES=2_000_000
MAX_CALLS=12

class BrowseError(ValueError):
    pass

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        return None

def plan(profile, maximum='', extra='', limit=25, pages=1):
    if profile not in PROFILES or type(pages) is not int or not 1<=pages<=3 or len(PROFILES[profile])*pages>MAX_CALLS:
        raise ValueError('Profil lub limit zapytań (maks. 12)')
    if not isinstance(extra,str) or len(extra)>100 or any(ord(c)<32 for c in extra):
        raise ValueError('Dodatkowa fraza')
    return [dict(query=q,maximum=maximum,limit=limit,offset=i*limit) for q in ['Hot Wheels '+x+(' '+extra.strip() if extra.strip() else '') for x in PROFILES[profile]] for i in range(pages) if bp.request_spec(q,maximum,'fixed',limit,i*limit)]

def _get(url,headers):
    # Disable system proxies and redirects; HTTPS verification uses stdlib defaults.
    try:
        with build_opener(ProxyHandler({}),NoRedirect()).open(Request(url,headers=headers,method='GET'),timeout=15) as response:
            if response.status!=200 or response.headers.get_content_type()!='application/json':
                raise BrowseError('Nieoczekiwany typ odpowiedzi')
            return response.read(MAX_BYTES+1)
    except HTTPError as e:
        code=e.code; e.close()
        raise BrowseError({401:'401: token nieważny',403:'403: brak dostępu',429:'429: limit; zatrzymano'}.get(code,'HTTP '+str(code))) from None
    except (URLError,TimeoutError,OSError):
        raise BrowseError('Błąd połączenia; zatrzymano bez ponawiania') from None

def fetch(query, maximum='', limit=25, offset=0, *, token, environment, approved=False, transport=None):
    if environment not in ('sandbox','production') or approved is not True:
        raise BrowseError('Wymagane świadome potwierdzenie uprawnień i środowiska')
    if not isinstance(token,str) or not 8<=len(token)<=8192 or any(not 33<=ord(c)<=126 for c in token):
        raise BrowseError('Brak poprawnego tokenu aplikacji')
    spec=bp.request_spec(query,maximum,'fixed',limit,offset)
    url=spec['url'] if environment=='production' else spec['url'].replace('https://api.ebay.com/','https://api.sandbox.ebay.com/',1)
    headers={**spec['headers'],'Authorization':'Bearer '+token,'Accept-Encoding':'identity'}
    try:
        raw=(transport or _get)(url,headers)
    except BrowseError:raise
    except Exception:raise BrowseError('Błąd transportu; bez szczegółów poświadczeń') from None
    if not isinstance(raw,bytes) or len(raw)>MAX_BYTES:raise BrowseError('Odpowiedź przekracza limit lub ma zły typ')
    at=datetime.now(timezone.utc).isoformat()
    try:
        snap=bp.snapshot(raw.decode('utf-8'),spec,at,'authorized_unverified' if environment=='production' else 'synthetic')
    except (ValueError,TypeError,KeyError,UnicodeError,ArithmeticError):raise BrowseError('Nieprawidłowa odpowiedź Browse') from None
    return snap

def collect(requests, *, token, environment, approved=False, transport=None):
    if not isinstance(requests,list) or not 1<=len(requests)<=MAX_CALLS:raise ValueError('1 do 12 zapytań')
    # Validate entire batch before making any calls, no duplicate page requests.
    seen=set()
    for r in requests:
        if not isinstance(r,dict) or set(r)!={'query','maximum','limit','offset'}:raise ValueError('Pola zapytania')
        u=bp.request_spec(r['query'],r['maximum'],'fixed',r['limit'],r['offset'])['url']
        if u in seen:raise ValueError('Powtórzone zapytanie')
        seen.add(u)
    pages=[]; errors=[]
    for r in requests:
        try:pages.append(fetch(**r,token=token,environment=environment,approved=approved,transport=transport))
        except BrowseError as e:
            errors.append({'query':r['query'],'offset':r['offset'],'error':str(e)});break
    return {'pages':pages,'errors':errors,'planned':len(requests),'attempted':len(pages)+len(errors),'all_planned_calls_completed':len(pages)==len(requests)}

def review(batch, maximum_unit='2.00', minimum_quantity=10):
    cap=money(maximum_unit)
    if type(minimum_quantity) is not int or not 2<=minimum_quantity<=1000:raise ValueError('Minimum 2 do 1000 sztuk')
    offers={}; conflicts=set(); sources={}
    for p in batch['pages']:
        for o in p.offers:
            if o.item_id in offers and o!=offers[o.item_id]:conflicts.add(o.item_id)
            offers.setdefault(o.item_id,o);sources.setdefault(o.item_id,[]).append(p.query_url)
    rows=[]
    for key,o in offers.items():
        q=quantity_hint(o.title);total=o.total(); reasons=[]
        if key in conflicts:reasons.append('Sprzeczne obserwacje tego ID')
        if o.kind!='fixed':reasons.append('Nie jest wyłącznie Kup teraz')
        if q is None or q<minimum_quantity:reasons.append('Liczba sztuk niepewna lub za mała')
        if total is None:reasons.append('Nieznany koszt dostawy')
        unit=None
        if not reasons:
            unit=str(signed_round(money(total)/q))
            if money(total)>cap*q:reasons.append('Powyżej limitu kosztu sztuki')
        rows.append({'item_id':key,'title':o.title,'url':o.url,'asking_eur':o.asking,'shipping_eur':o.shipping,'quantity_title_hint':q,'unit_cost_hint_eur':unit,'needs_manual_review':True,'review_first':not reasons,'reasons':reasons,'matched_queries':len(set(sources[key])),'sold_price_eur':None})
    # Preserve discovery order (eBay relevance/order); flag candidates, do not re-sort.
    return {'source':'active_listings_only','page_sources':sorted({p.source for p in batch['pages']}),'verified_market_data':False,'sale_inference':False,'complete_market_scan':False,'planned':batch['planned'],'attempted':batch['attempted'],'all_planned_calls_completed':batch['all_planned_calls_completed'],'errors':batch['errors'],'page_rejections':sum(len(p.rejected) for p in batch['pages']),'rows':rows}
