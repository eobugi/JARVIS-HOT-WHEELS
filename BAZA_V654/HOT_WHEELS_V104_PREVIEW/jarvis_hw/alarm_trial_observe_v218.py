"""Separate physical declarations and explicitly requested receipt lookups."""
import platform,re
from . import alarm_trial_store_v216 as ledger
from .auction_watch_v119 import timestamp
from .pushover_v127 import receipt_status

def observe(path,manifest,mode,priority,*,seen,heard,locked,ack=False,confirmed=False):
    if confirmed is not True or priority not in ('normal','urgent') or not all(type(v) is bool for v in (seen,heard,locked,ack)):raise ValueError('Explicit observation required')
    if mode=='local' and (platform.system(),platform.machine())!=('Darwin','arm64'):raise ValueError('Requires Apple Silicon')
    if not (seen and heard and locked and (priority=='normal' or ack)):raise ValueError('Incomplete observation; keep pending')
    with ledger.store(path,manifest,mode) as (db,_):
        if db.execute("UPDATE trials SET observed=1 WHERE priority=? AND state='accepted'",(priority,)).rowcount!=1:raise ValueError('No accepted test')
    return ledger.summary(path,manifest,mode)

def poll(path,manifest,mode,now,*,authorized=False,lookup=receipt_status,env=None):
    if authorized is not True:raise ValueError('Explicit approval required')
    if mode=='local' and (platform.system(),platform.machine())!=('Darwin','arm64'):raise ValueError('Requires Apple Silicon')
    if mode=='simulation' and lookup is receipt_status:raise ValueError('Simulation requires fake lookup')
    t=timestamp(now)
    if not isinstance(env,dict) or not isinstance(env.get('JARVIS_PUSHOVER_TOKEN'),str) or not re.fullmatch('[A-Za-z0-9]{30}',env['JARVIS_PUSHOVER_TOKEN']):raise ValueError('Invalid token')
    with ledger.store(path,manifest,mode) as (db,_):
        row=db.execute("SELECT receipt,polled,poll_state FROM trials WHERE priority='urgent' AND state='accepted'").fetchone()
        if not row or not re.fullmatch('[A-Za-z0-9]{30}',row[0] or ''):raise ValueError('No urgent receipt')
        receipt,old,state=row
        if old and t<timestamp(old):raise ValueError('Clock rollback')
        if state in ('acknowledged','expired'):return {'state':state,'lookup_performed':False}
        if old and (t-timestamp(old)).total_seconds()<5:return {'state':'throttled','lookup_performed':False}
        db.execute("UPDATE trials SET polled=?,poll_state='unknown' WHERE priority='urgent'",(now,))
    try:r=lookup(receipt,authorized=True,env=env,**({"diagnostics":True} if lookup is receipt_status else {}))
    except Exception:r={}
    state=r.get('state') if isinstance(r,dict) and r.get('receipt')==receipt else None
    if state not in ('acknowledged','expired','pending'):state='unknown'
    with ledger.store(path,manifest,mode) as (db,_):
        if db.execute("UPDATE trials SET poll_state=? WHERE priority='urgent' AND polled=? AND receipt=?",(state,now,receipt)).rowcount!=1:state='superseded'
        from .trial_v440 import record
        change=record(db,r,state)
    return {'delivery_change':change,'state':state,'lookup_performed':True,'physical_verified':False}
