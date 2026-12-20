"""Separate durable receipt journal for V137. Polling only, never sends messages."""
import sqlite3,os,re
from pathlib import Path
from contextlib import contextmanager
from .attempt_status_v141 import inspect
from .monitor_config_v140 import private_file,private_dir
from .auction_watch_v119 import timestamp
APP_ID=1246254402
@contextmanager
def store(path):
    p=Path(path);private_dir(p.parent)
    try:os.close(os.open(p,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600))
    except FileExistsError:pass
    private_file(p)
    db=sqlite3.connect(p,isolation_level=None,timeout=5)
    try:
        db.execute('BEGIN IMMEDIATE');app=db.execute('PRAGMA application_id').fetchone()[0];tables={x[0] for x in db.execute("SELECT name FROM sqlite_master WHERE name NOT LIKE 'sqlite_%'")}
        if app==0 and not tables:
            db.execute(f'PRAGMA application_id={APP_ID}');db.execute('CREATE TABLE receipts(listing TEXT PRIMARY KEY, approval TEXT NOT NULL, receipt TEXT UNIQUE NOT NULL, polled TEXT NOT NULL, state TEXT NOT NULL)')
        elif app!=APP_ID or tables!={'receipts'}:raise ValueError('Wrong receipt journal')
        yield db;db.commit()
    except BaseException:db.rollback();raise
    finally:db.close()

def poll_once(ledger,journal,listing,now,*,poll,authorized=False):
    if authorized is not True:raise ValueError('Explicit receipt authorization required')
    t=timestamp(now);rows=[r for r in inspect(ledger) if r['listing']==listing and r['priority']=='urgent' and r['state']=='accepted']
    if len(rows)!=1:raise ValueError('No accepted urgent attempt')
    r=rows[0];receipt=r['provider_id'];approval=r['approval']
    if not re.fullmatch(r'[A-Za-z0-9]{30}',receipt) or t<timestamp(r['at']):raise ValueError('Invalid receipt or time')
    with store(journal) as db:
        old=db.execute('SELECT approval,receipt,polled,state FROM receipts WHERE listing=?',(listing,)).fetchone()
        if old:
            if old[:2]!=(approval,receipt) or t<timestamp(old[2]):raise ValueError('Receipt binding or clock changed')
            if old[3] in ('acknowledged','expired'):return old[3]
            if (t-timestamp(old[2])).total_seconds()<5:return 'throttled'
        db.execute('INSERT INTO receipts VALUES (?,?,?,?,?) ON CONFLICT(listing) DO UPDATE SET polled=excluded.polled,state=excluded.state',(listing,approval,receipt,now,'unknown'))
    try:result=poll(receipt)
    except Exception:result={}
    state=result.get('state') if isinstance(result,dict) and result.get('receipt')==receipt else 'unknown'
    if state not in ('pending','acknowledged','expired'):state='unknown'
    with store(journal) as db:
        if db.execute('UPDATE receipts SET state=? WHERE listing=? AND approval=? AND receipt=? AND polled=?',(state,listing,approval,receipt,now)).rowcount!=1:return 'superseded'
    return state
