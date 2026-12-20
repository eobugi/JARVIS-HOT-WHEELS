"""Read-only inspection of V137 attempts, never creating or changing its ledger."""
import sqlite3,re
from contextlib import closing
from .monitor_config_v140 import private_file,private_dir
from .auction_watch_v119 import timestamp
from .one_shot_v137 import APP_ID
from .transfer import hash_ok

def inspect(path):
    p=private_file(path);private_dir(p.parent)
    with closing(sqlite3.connect(p.absolute().as_uri()+'?mode=ro',uri=True)) as db:
        db.execute('PRAGMA query_only=ON')
        if db.execute('PRAGMA application_id').fetchone()[0]!=APP_ID: raise ValueError('Wrong ledger')
        if db.execute('PRAGMA quick_check').fetchall()!=[('ok',)]: raise ValueError('Corrupt ledger')
        rows=db.execute('SELECT listing,priority,approval,at,state,provider_id FROM attempts ORDER BY at,listing,priority').fetchall()
    out=[];seen=set()
    for listing,priority,approval,at,state,provider in rows:
        timestamp(at)
        if not isinstance(listing,str) or not re.fullmatch(r'\d{12}',listing) or priority not in ('normal','urgent') or not hash_ok(approval) or state not in ('sending','unknown','failed','accepted') or (listing,priority) in seen: raise ValueError('Invalid attempt')
        if state=='accepted':
            if not isinstance(provider,str) or not re.fullmatch(r'[A-Za-z0-9]{1,128}',provider):raise ValueError('Invalid provider identifier')
        elif provider is not None: raise ValueError('Unexpected provider identifier')
        seen.add((listing,priority));out.append(dict(listing=listing,priority=priority,approval=approval,at=at,state=state,provider_id=provider))
    return out

def public_status(path):
    return [{**{k:x[k] for k in ('listing','priority','at','state')},'receipt_poll_possible':x['priority']=='urgent' and x['state']=='accepted' and len(x['provider_id'])==30,'delivery_confirmed':False} for x in inspect(path)]
