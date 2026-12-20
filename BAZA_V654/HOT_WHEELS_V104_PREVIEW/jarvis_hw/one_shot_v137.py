"""Durable at-most-one attempt per listing and urgency in a dedicated local ledger."""
import sqlite3,os,re
from pathlib import Path
from contextlib import contextmanager
from .alarm_permit_v136 import validate
from .auction_watch_v119 import timestamp
from .pushover_v127 import send
from .monitor_config_v140 import private_dir,private_file
from .transfer import hash_ok
from .durable_schedule_v143 import file_identity,require_identity

APP_ID=1246254397
@contextmanager
def store(path,*,create=True):
    p=Path(path);private_dir(p.parent)
    if p.is_symlink(): raise ValueError('Symlink ledger')
    created=False
    if create and not p.exists():
        try:
            os.close(os.open(p,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600));created=True
        except FileExistsError: pass
    private_file(p)
    db=sqlite3.connect(p.absolute().as_uri()+"?mode=rw",uri=True,timeout=5,isolation_level=None)
    try:
        db.execute('PRAGMA trusted_schema=OFF');db.execute('BEGIN IMMEDIATE')
        app=db.execute('PRAGMA application_id').fetchone()[0]
        tables={x[0] for x in db.execute("SELECT name FROM sqlite_master WHERE name NOT LIKE 'sqlite_%'")}
        if created and app==0 and not tables:
            db.execute(f'PRAGMA application_id={APP_ID}')
            db.execute('CREATE TABLE attempts(listing TEXT, priority TEXT, approval TEXT NOT NULL, at TEXT NOT NULL, state TEXT NOT NULL, provider_id TEXT, PRIMARY KEY(listing,priority))')
        elif app!=APP_ID or tables!={'attempts'} or db.execute("SELECT type,name FROM sqlite_master WHERE name NOT LIKE 'sqlite_%'").fetchall()!=[('table','attempts')]: raise ValueError('Wrong ledger')
        yield db;db.commit()
    except BaseException: db.rollback();raise
    finally: db.close()


def deliver(path,permit,evidence,profile,confirmation,*,clock,authorized=False,transport=send,env=None):
    if authorized is not True: raise ValueError('Explicit authorization required')
    now=clock();p=validate(permit,evidence,profile,now,confirmation)
    with store(path) as db:
        for listing,priority,approval,at,state,provider in db.execute('SELECT listing,priority,approval,at,state,provider_id FROM attempts'):
            if not isinstance(listing,str) or not re.fullmatch(r'[0-9]{12}',listing) or priority not in ('normal','urgent') or not hash_ok(approval) or state not in ('sending','unknown','failed','accepted'):
                raise ValueError('Invalid attempt')
            if (state=='accepted' and (not isinstance(provider,str) or not re.fullmatch(r'[A-Za-z0-9]{1,128}',provider))) or (state!='accepted' and provider is not None):raise ValueError('Invalid provider identifier')
            if timestamp(at)>timestamp(now):raise ValueError('Clock rollback')
        if db.execute('SELECT 1 FROM attempts WHERE listing=? AND (priority=? OR priority=\'urgent\')',(p['listing_id'],p['priority'])).fetchone(): return {'state':'duplicate_blocked'}
        db.execute('INSERT INTO attempts VALUES (?,?,?,?,?,NULL)',(p['listing_id'],p['priority'],permit['approval_code'],now,'sending'));identity=file_identity(path)
    # Claim committed before transport. Crashes/unknown outcomes never auto-retry.
    try:
        fresh=clock()
        if timestamp(fresh)<timestamp(now):raise ValueError('Clock rollback after reservation')
        validate(permit,evidence,profile,fresh,confirmation);require_identity(path,identity)
        with store(path,create=False) as db:
            require_identity(path,identity)
            if db.execute('SELECT approval,at,state,provider_id FROM attempts WHERE listing=? AND priority=?',(p['listing_id'],p['priority'])).fetchone()!=(permit['approval_code'],now,'sending',None):raise ValueError('Claim changed before transport')
        remaining=int((timestamp(p['ends_at'])-timestamp(fresh)).total_seconds())
        message=f"TEST JARVIS – sprawdzona aukcja eBay\n{p['title'][:300]}\n{p['quantity']} aut (potwierdzenie operatora), bieżący koszt {p['total_cents']//100},{p['total_cents']%100:02d} EUR\n{p['url']}\nKoniec: {p['ends_at']}"
        reply=transport(message,p['priority'],authorized=True,env=env,remaining=remaining-20)
    except Exception: reply={'state':'unknown'}
    state=reply.get('state') if isinstance(reply,dict) else None
    provider=reply.get('provider_id') if isinstance(reply,dict) else None
    if state=='accepted' and reply.get('acknowledged',False) is False and isinstance(provider,str) and 1<=len(provider)<=128 and provider.isascii() and provider.isalnum(): pass
    elif state=='failed': provider=None
    else: state='unknown';provider=None
    require_identity(path,identity)
    with store(path,create=False) as db:
        require_identity(path,identity)
        cur=db.execute("UPDATE attempts SET state=?,provider_id=? WHERE listing=? AND priority=? AND approval=? AND at=? AND state='sending' AND provider_id IS NULL",(state,provider,p['listing_id'],p['priority'],permit['approval_code'],now))
        if cur.rowcount!=1: raise ValueError('Claim lost')
    return dict(state=state,provider_id=provider,acknowledged=False)
