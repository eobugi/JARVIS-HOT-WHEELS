"""Local alert intents, never transport, with stable per-listing escalation keys."""
from .auction_watch_v119 import evaluate
from .transfer import encoded
from .workflow import digest

def validate_profile(profile):
    if not isinstance(profile,dict) or set(profile)!={'policy','windows_seconds'}:raise ValueError('Profile schema')
    p=profile['policy'];w=profile['windows_seconds']
    if not isinstance(p,dict) or not isinstance(w,list) or not 1<=len(w)<=5 or any(type(x) is not int or not 1<=x<=86400 for x in w) or w!=sorted(set(w),reverse=True) or type(p.get('within_seconds')) is not int or w[0]>p['within_seconds']:raise ValueError('Alert windows must descend within policy')
    return digest(encoded(profile))

def plan(current,profile,as_of,previous=None,prior_intents=()):
    profile_id=validate_profile(profile);report=evaluate(current,profile['policy'],as_of,previous)
    seen={}
    for e in prior_intents:
        if e['profile_sha256']!=profile_id:raise ValueError('Different alert profile')
        k=e['listing_id'];w=e['window_seconds']
        if w not in profile['windows_seconds'] or e['event_id']!=event_id(profile_id,k,w):raise ValueError('Invalid prior intent')
        seen[k]=min(w,seen.get(k,w))
    intents=[]
    for row in report['rows']:
        if not row['eligible']:continue
        matching=[w for w in profile['windows_seconds'] if row['remaining_seconds']<=w]
        if not matching:continue
        w=min(matching);k=row['id']
        if k in seen and w>=seen[k]:continue
        intents.append(dict(event_id=event_id(profile_id,k,w),profile_sha256=profile_id,listing_id=k,window_seconds=w,priority='urgent' if w==min(profile['windows_seconds']) else 'normal',as_of=as_of,source=current['source'],title=row['title'],url=row['url'],remaining_seconds=row['remaining_seconds'],current_total_cents=row['current_total_cents'],declared_quantity=row['declared_quantity'],delivery_status='not_sent',source_verified=False))
    return dict(schema='jarvis-alert-plan-v121',profile_sha256=profile_id,report=report,intents=intents,notifications_sent=False,automatic_bidding=False)

def event_id(profile_id,k,w):return digest(encoded([profile_id,k,w]))
