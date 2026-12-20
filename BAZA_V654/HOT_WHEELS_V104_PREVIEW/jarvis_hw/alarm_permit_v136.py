"""Bind one explicitly approved alarm to one immutable reviewed listing and policy."""
from . import reviewed_auction_v130 as r, auction_alert_v121 as a
from .auction_watch_v119 import timestamp
from .transfer import encoded
from .workflow import digest


def preview(evidence, profile, now):
    packet=r.verify(evidence,now)
    plan=a.plan(packet['snapshot'],profile,now)
    if len(plan['intents'])!=1: raise ValueError('No eligible single alert')
    intent=plan['intents'][0]
    if intent['remaining_seconds']<60: raise ValueError('Too little time for safe manual delivery')
    # Approval is tied to exact evidence, including manual confirmations and profile.
    out=dict(schema='jarvis-one-shot-permit-v136',evidence_sha256=digest(encoded(evidence)),profile_sha256=plan['profile_sha256'],listing_id=intent['listing_id'],priority=intent['priority'],window_seconds=intent['window_seconds'],event_id=intent['event_id'],title=intent['title'],url=intent['url'],quantity=intent['declared_quantity'],total_cents=intent['current_total_cents'],ends_at=evidence['review']['ends_at'],created_at=now)
    out['approval_code']=digest(encoded(out));return out


def validate(permit, evidence, profile, now, confirmation):
    if not isinstance(permit,dict): raise ValueError('Permit required')
    expected=preview(evidence,profile,permit['created_at'])
    if encoded(permit)!=encoded(expected) or confirmation!='SEND '+expected['approval_code']: raise ValueError('Explicit exact approval required')
    if not 0<=(timestamp(now)-timestamp(permit['created_at'])).total_seconds()<=60: raise ValueError('Approval expired')
    fresh=preview(evidence,profile,now)
    if any(fresh[k]!=permit[k] for k in ('event_id','priority','window_seconds','total_cents','quantity','ends_at')): raise ValueError('Alert changed; review again')
    return fresh
