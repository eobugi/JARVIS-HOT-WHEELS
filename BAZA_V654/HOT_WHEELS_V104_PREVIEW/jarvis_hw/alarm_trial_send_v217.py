"""Explicit, single test message via the existing adapter. No secret output."""
import platform,re
from . import alarm_trial_store_v216 as ledger
from .pushover_v127 import send

def run(path,manifest,mode,priority,*,authorized=False,transport=send,env=None):
    if authorized is not True:raise ValueError('Explicit approval required')
    if mode=='local' and (platform.system(),platform.machine())!=('Darwin','arm64'):raise ValueError('Requires Apple Silicon')
    if mode=='simulation' and transport is send:raise ValueError('Simulation needs a fake transport')
    if not isinstance(env,dict) or env.get('JARVIS_PUSHOVER_DEVICE')!='iphone':raise ValueError('Selected iphone required')
    # Reject malformed credentials before making a durable claim.
    if any(not isinstance(env.get(k),str) or not re.fullmatch('[A-Za-z0-9]{30}',env[k]) for k in ('JARVIS_PUSHOVER_TOKEN','JARVIS_PUSHOVER_USER')):raise ValueError('Invalid credentials')
    tag=ledger.claim(path,manifest,mode,priority)
    try:r=transport('TEST JARVIS '+tag+' '+priority.upper()+': nie jest to aukcja.',priority,authorized=True,env=env,remaining=120 if priority=='urgent' else 60,sound=None if priority=='urgent' else 'incoming')
    except Exception:r={}
    state=r.get('state') if isinstance(r,dict) else None
    receipt=None
    if state=='accepted' and priority=='urgent':
        key=r.get('provider_id')
        if isinstance(key,str) and re.fullmatch('[A-Za-z0-9]{30}',key):receipt=key
        else:state='unknown'
    if state not in ('accepted','failed'):state='unknown'
    ledger.finish(path,manifest,mode,priority,state,receipt)
    return dict(state=state,tag=tag,priority=priority,mode=mode,physical_verified=False,automatic_retry=False)
