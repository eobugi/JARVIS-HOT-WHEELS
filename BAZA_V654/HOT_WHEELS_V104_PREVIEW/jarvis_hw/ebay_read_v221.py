"""One read through V128; preserve reason codes without provider error text."""
from .ebay_gate_v220 import query_text,token_env
from .ebay_browse_v128 import probe,parse
from .reviewed_auction_v130 import _json
from .pushover_v127 import http
from .auction_watch_v119 import timestamp
from .workflow import digest
from datetime import datetime,timezone

def utc():return datetime.now(timezone.utc).isoformat(timespec='seconds')

def read_once(query,token,*,authorized=False,request=http,clock=utc):
    if authorized is not True:raise ValueError('Explicit approval required')
    env=token_env(token);query_text(query);calls=[]
    def intercept(req):
        if calls:raise ValueError('Single request only')
        calls.append(None)
        status,raw,headers=request(req)
        try:cap=clock()
        except Exception:cap=None
        calls[0]=(status,raw,cap)
        return status,raw,headers
    try:result=probe(query,authorized=True,request=intercept,env=env)
    except (ValueError,TypeError,AttributeError):return {'state':'invalid_response'}
    if len(calls)!=1 or calls[0] is None:return {'state':'network_unknown'}
    code,raw,cap=calls[0]
    states={400:'bad_request',401:'token_rejected',403:'access_denied',429:'rate_limited'}
    if type(code) is not int or not 100<=code<=599:return {'state':'invalid_response'}
    if code!=200:return {'state':states.get(code,'provider_unavailable')}
    if result.get('state')!='received':return {'state':'invalid_response'}
    try:
        timestamp(cap);data=_json(raw)
        if 'itemSummaries' not in data and (type(data.get('total')) is not int or data['total']!=0):raise ValueError('Unconfirmed empty')
        parsed=parse(data)
    except (ValueError,TypeError,AttributeError):return {'state':'invalid_response'}
    state='received' if parsed['rows'] else ('empty' if not parsed['skipped'] and data.get('total')==0 and not parsed['has_next'] else 'no_reviewable_rows')
    return dict(state=state,raw=raw,captured_at=cap,raw_sha256=digest(raw))
