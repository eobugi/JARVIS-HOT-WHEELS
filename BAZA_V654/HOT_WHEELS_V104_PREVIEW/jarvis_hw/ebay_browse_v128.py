"""Read-only eBay DE Browse API probe. No bidding; no claims of live access."""
import json,os,urllib.parse,urllib.request,re
from decimal import Decimal
from datetime import datetime,timezone
from .pushover_v127 import http
from .auction_watch_v119 import timestamp
URL='https://api.ebay.com/buy/browse/v1/item_summary/search'

def money(obj):
    if not isinstance(obj,dict) or obj.get('currency')!='EUR':return None
    val=obj.get('value')
    if not isinstance(val,str) or not re.fullmatch(r'[0-9]{1,7}(?:\.[0-9]{1,2})?',val):return None
    n=int(Decimal(val)*100);return n if n<=100_000_000 else None

def parse(data):
    if not isinstance(data,dict) or 'errors' in data:raise ValueError('Invalid Browse response')
    from .browse_envelope_v250 import validate_page
    items=validate_page(data)
    rows=[];skips=0;seen=set()
    for x in items:
        if not isinstance(x,dict):skips+=1;continue
        m=re.fullmatch(r'v1\|([0-9]{9,15})\|0',x.get('itemId') if isinstance(x.get('itemId'),str) else '')
        if not m or not isinstance(x.get('buyingOptions'),list) or 'AUCTION' not in x['buyingOptions'] or not isinstance(x.get('title'),str) or not 1<=len(x['title'])<=500:skips+=1;continue
        k=m[1]
        if k in seen:raise ValueError('Duplicate listing')
        seen.add(k);end=x.get('itemEndDate')
        try:
            if not isinstance(end,str) or not re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{1,6})?(?:Z|[+-][0-9]{2}:[0-9]{2})',end):raise ValueError('Invalid end date')
            if not end.endswith('Z') and (int(end[-5:-3])>23 or int(end[-2:])>59):raise ValueError('Invalid offset')
            dt=datetime.fromisoformat(end.replace('Z','+00:00'))
            if dt.tzinfo is None:raise ValueError()
            end=dt.astimezone(timezone.utc).isoformat(timespec='seconds');timestamp(end)
        except (ValueError,TypeError,AttributeError,OverflowError):end=None
        options=x.get('shippingOptions');shipping=None
        if isinstance(options,list) and len(options)==1 and isinstance(options[0],dict):shipping=money(options[0].get('shippingCost'))
        rows.append(dict(id=k,url='https://www.ebay.de/itm/'+k,title=x['title'],format='auction',status='unknown',currency='EUR',bid_cents=money(x.get('currentBidPrice')),shipping_cents=shipping,declared_quantity=None,ends_at=end))
    return dict(rows=rows,skipped=skips,has_next=bool(data.get('next')),source_verified=False,prices_are_sold=False,quantity_requires_review=True)

def probe(query,*,authorized=False,request=http,env=None):
    if authorized is not True:raise ValueError('Explicit authorization required')
    env=os.environ if env is None else env;token=env.get('JARVIS_EBAY_ACCESS_TOKEN')
    if not isinstance(token,str) or not 1<=len(token)<=8192 or any(not 33<=ord(c)<=126 for c in token):raise ValueError('Missing or invalid eBay token')
    if not isinstance(query,str) or not 1<=len(query)<=100 or not query.strip() or any(ord(c)<32 or ord(c)==127 or 0xD800<=ord(c)<=0xDFFF for c in query):raise ValueError('Invalid query')
    req=urllib.request.Request(URL+'?'+urllib.parse.urlencode({'q':query,'filter':'buyingOptions:{AUCTION},deliveryCountry:DE','limit':20,'sort':'endingSoonest'}),headers={'Authorization':'Bearer '+token,'X-EBAY-C-MARKETPLACE-ID':'EBAY_DE','Accept':'application/json'},method='GET')
    try:status,raw,_=request(req)
    except Exception:return {'state':'unavailable'}
    if type(status) is not int or not 100<=status<=599:return {'state':'invalid_response'}
    if status!=200:return {'state':'unavailable','http_status':status}
    from .browse_transport_v251 import decode_response
    try:return dict(state='received',**parse(decode_response(raw)))
    except (ValueError,TypeError,RecursionError):return {'state':'invalid_response'}
