"""Bind a manually reviewed listing to exact Browse response bytes. No external authentication."""
import base64,csv,io,json
from .auction_watch_v119 import timestamp,cents
from .ebay_browse_v128 import parse
from .auction_source_v120 import pack,FIELDS
from .workflow import digest
from .transfer import encoded

MAX_RAW=65536

def _json(raw):
    from .browse_transport_v251 import decode_response
    return decode_response(raw)

def build(raw,captured_at,review,as_of):
    cap=timestamp(captured_at);now=timestamp(as_of)
    if not 0<=(now-cap).total_seconds()<=120:raise ValueError('Stale/future source')
    parsed=parse(_json(raw));fields={'raw_sha256','listing_id','reviewed_at','quantity','shipping_cents','bid_cents','active_confirmed','shipping_for_destination_confirmed','quantity_confirmed','ends_at','title'}
    if not isinstance(review,dict) or set(review)!=fields or review['raw_sha256']!=digest(raw):raise ValueError('Review binding')
    rev=timestamp(review['reviewed_at'])
    if not cap<=rev<=now or (now-rev).total_seconds()>120:raise ValueError('Stale/future review')
    matches=[r for r in parsed['rows'] if r['id']==review['listing_id']]
    if len(matches)!=1:raise ValueError('Listing not found')
    r=matches[0]
    if any(review[k] is not True for k in ('active_confirmed','shipping_for_destination_confirmed','quantity_confirmed')):raise ValueError('Explicit review required')
    if type(review['quantity']) is not int or not 1<=review['quantity']<=100000:raise ValueError('Quantity unknown')
    if any(not cents(review[k]) or review[k]!=r[k] for k in ('shipping_cents','bid_cents')):raise ValueError('Costs unknown or changed')
    if review['title']!=r['title'] or review['ends_at']!=r['ends_at'] or not r['ends_at'] or timestamp(r['ends_at'])<=now:raise ValueError('Listing changed or ended')
    row=dict(r,status='active',declared_quantity=review['quantity'])
    f=io.StringIO(newline='');w=csv.writer(f);w.writerow(FIELDS);w.writerow([row[k] for k in FIELDS]);packet=pack(f.getvalue().encode(),captured_at,'manual_review')
    return dict(schema='jarvis-reviewed-auction-v130',raw_b64=base64.b64encode(raw).decode(),raw_sha256=digest(raw),captured_at=captured_at,review=review,as_of=as_of,packet=packet,source_authenticated=False,prices_are_sold=False)

def verify(evidence,now):
    if not isinstance(evidence,dict) or evidence.get('schema')!='jarvis-reviewed-auction-v130':raise ValueError('Evidence schema')
    b=evidence['raw_b64']
    if not isinstance(b,str) or len(b)>4*((MAX_RAW+2)//3):raise ValueError('Evidence limit')
    raw=base64.b64decode(b,validate=True)
    if encoded(build(raw,evidence['captured_at'],evidence['review'],evidence['as_of']))!=encoded(evidence):raise ValueError('Evidence mismatch')
    if timestamp(now)<timestamp(evidence['as_of']):raise ValueError('Future evidence')
    build(raw,evidence['captured_at'],evidence['review'],now)
    return evidence['packet']

def capture(query,*,authorized=False,request=None,env=None,clock=None):
    """One read-only request via V128; return bytes locally, never print the response."""
    from .ebay_browse_v128 import probe
    from .pushover_v127 import http
    from datetime import datetime,timezone
    request=http if request is None else request
    clock=(lambda:datetime.now(timezone.utc).isoformat(timespec='seconds')) if clock is None else clock
    received=[]
    def intercept(req):
        status,raw,headers=request(req)
        if status==200 and isinstance(raw,bytes) and 0<len(raw)<=MAX_RAW:received.append((raw,clock()))
        return status,raw,headers
    result=probe(query,authorized=authorized,request=intercept,env=env)
    if result.get('state')!='received' or len(received)!=1:return {'state':'unavailable'}
    raw,cap=received[0];timestamp(cap);parse(_json(raw))
    return dict(state='received',raw=raw,captured_at=cap,raw_sha256=digest(raw),source_authenticated=False)

def main(argv=None):
    import argparse,getpass,os,warnings
    from pathlib import Path
    p=argparse.ArgumentParser(description='One explicitly approved read-only capture, no bidding or alerts.')
    p.add_argument('--confirm-live',action='store_true');p.add_argument('--query',default='Hot Wheels Sammlung');p.add_argument('--out',required=True);a=p.parse_args(argv)
    if not a.confirm_live:p.error('Explicit authorization required')
    out=Path(a.out)
    if out.exists() or out.is_symlink():p.error('Output exists')
    env=dict(os.environ)
    try:
        with warnings.catch_warnings():
            warnings.simplefilter('error',getpass.GetPassWarning)
            if not env.get('JARVIS_EBAY_ACCESS_TOKEN'):env['JARVIS_EBAY_ACCESS_TOKEN']=getpass.getpass('JARVIS_EBAY_ACCESS_TOKEN: ')
        result=capture(a.query,authorized=True,env=env)
        if result['state']!='received':print(json.dumps(result));return 1
        raw=result.pop('raw')
        with os.fdopen(os.open(out,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600),'wb') as f:f.write(raw)
        print(json.dumps(result));return 0
    except (ValueError,OSError,EOFError,getpass.GetPassWarning):print('{"state":"capture_error"}');return 1
if __name__=='__main__':raise SystemExit(main())
