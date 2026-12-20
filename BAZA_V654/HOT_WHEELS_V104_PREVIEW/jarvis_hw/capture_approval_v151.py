"""Bind human-reviewed listing and one-shot approval to latest capture."""
import base64,json
from .capture_select_v150 import select
from .listing_review_v135 import review
from .alarm_permit_v136 import preview,validate as validate_permit
from .transfer import encoded
from .workflow import digest


def prepare(cfg,directory,selection,quantity,now,*,confirmed=False):
    if confirmed is not True or not isinstance(selection,dict) or not isinstance(selection.get('listing_id'),str):raise ValueError('Review current selection explicitly')
    fresh,r=select(cfg,directory,selection['listing_id'],now)
    if encoded(fresh)!=encoded(selection): raise ValueError('Review current selection explicitly')
    ev=review(base64.b64decode(r['raw_b64'],validate=True),r['captured_at'],fresh['listing_id'],quantity,now,confirmed=True)
    p=preview(ev,cfg['profile'],now)
    out=dict(schema='jarvis-capture-approval-v151',selection=fresh,evidence=ev,permit=p)
    return dict(out,approval_code=digest(encoded(out)))


def verify(cfg,directory,approval,now,confirmation):
    if not isinstance(approval,dict) or set(approval)!={'schema','selection','evidence','permit','approval_code'} or not isinstance(confirmation,str):raise ValueError('Approval schema')
    try:
        approval=json.loads(encoded(approval))
        s=approval['selection'];ev=approval['evidence'];p=approval['permit']
        listing=s['listing_id'];quantity=ev['review']['quantity'];as_of=ev['as_of']
        if not isinstance(p,dict):raise ValueError('Permit schema')
    except (TypeError,KeyError,ValueError,RecursionError) as e:raise ValueError('Approval schema') from e
    current,_=select(cfg,directory,listing,now)
    if encoded(current)!=encoded(s): raise ValueError('Capture changed; review again')
    expected=prepare(cfg,directory,s,quantity,as_of,confirmed=True)
    if encoded(approval)!=encoded(expected) or confirmation!='SEND '+expected['approval_code']: raise ValueError('Exact approval required')
    validate_permit(p,ev,cfg['profile'],now,'SEND '+p['approval_code'])
    return ev,p
