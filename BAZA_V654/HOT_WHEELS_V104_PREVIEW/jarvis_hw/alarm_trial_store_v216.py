"""Private two-alarm session ledger. Claims survive crashes; no retry on same session."""
import os,re,sqlite3,secrets
from contextlib import contextmanager
from pathlib import Path
from .monitor_config_v140 import private_file,private_dir
from .auction_watch_v119 import timestamp
APP=1246254476

def _hash(s):return isinstance(s,str) and re.fullmatch('[a-f0-9]{64}',s) is not None

def create(path,manifest,mode):
    if not _hash(manifest) or mode not in ('simulation','local'):raise ValueError('Invalid session')
    p=Path(path);private_dir(p.parent);os.close(os.open(p,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600))
    db=sqlite3.connect(p)
    try:
        with db:
            db.execute(f'PRAGMA application_id={APP}')
            db.execute('CREATE TABLE meta (manifest TEXT, mode TEXT, tag TEXT)')
            db.execute('INSERT INTO meta VALUES (?,?,?)',(manifest,mode,secrets.token_hex(4)))
            db.execute('CREATE TABLE trials (priority TEXT PRIMARY KEY, state TEXT NOT NULL, receipt TEXT, observed INTEGER NOT NULL DEFAULT 0, polled TEXT, poll_state TEXT)')
    finally:db.close()

def _validate_trials(db):
    rows=db.execute('SELECT priority,state,receipt,observed,polled,poll_state FROM trials').fetchall()
    seen={}
    for pr,st,receipt,obs,polled,poll_state in rows:
        if pr not in ('normal','urgent') or pr in seen or st not in ('sending','accepted','failed','unknown') or type(obs) is not int or obs not in (0,1):raise ValueError('Invalid trial state')
        if obs and st!='accepted':raise ValueError('Observation without accepted trial')
        if pr=='urgent' and st=='accepted':
            if not isinstance(receipt,str) or not re.fullmatch('[A-Za-z0-9]{30}',receipt):raise ValueError('Invalid receipt')
            if (polled is None)!=(poll_state is None):raise ValueError('Incomplete poll evidence')
            if polled is not None:
                timestamp(polled)
                if poll_state not in ('unknown','pending','acknowledged','expired'):raise ValueError('Invalid poll state')
        elif any(v is not None for v in (receipt,polled,poll_state)):raise ValueError('Unexpected receipt evidence')
        seen[pr]=(st,obs)
    if 'urgent' in seen and seen.get('normal')!=('accepted',1):raise ValueError('Urgent without normal observation')

@contextmanager
def store(path,manifest,mode,readonly=False):
    p=Path(path);private_dir(p.parent);private_file(p)
    db=sqlite3.connect(p.resolve().as_uri()+('?mode=ro' if readonly else '?mode=rw'),uri=True,isolation_level=None,timeout=5)
    try:
        db.execute('BEGIN' if readonly else 'BEGIN IMMEDIATE')
        if db.execute('PRAGMA application_id').fetchone()!=(APP,):raise ValueError('Wrong ledger')
        m=db.execute('SELECT manifest,mode,tag FROM meta').fetchall()
        if len(m)!=1 or m[0][:2]!=(manifest,mode) or not re.fullmatch('[a-f0-9]{8}',m[0][2]):raise ValueError('Wrong session')
        _validate_trials(db)
        yield db,m[0][2]
        _validate_trials(db);db.commit()
    except BaseException:db.rollback();raise
    finally:db.close()

def summary(path,manifest,mode):
    with store(path,manifest,mode,True) as (db,tag):
        rows={p:dict(state=s,observed=bool(o),receipt_state=r) for p,s,o,r in db.execute('SELECT priority,state,observed,poll_state FROM trials')}
    ready=all(rows.get(p,{}).get('state')=='accepted' and rows[p]['observed'] for p in ('normal','urgent')) and rows['urgent']['receipt_state']=='acknowledged'
    return dict(mode=mode,tag=tag,trials=rows,trial_sequence_complete=ready,physical_verified=False,ebay_authorized=False)

def claim(path,manifest,mode,priority):
    if priority not in ('normal','urgent'):raise ValueError('Invalid priority')
    with store(path,manifest,mode) as (db,tag):
        if db.execute('SELECT 1 FROM trials WHERE priority=?',(priority,)).fetchone():raise ValueError('Attempt already reserved')
        if priority=='urgent' and db.execute("SELECT 1 FROM trials WHERE priority='normal' AND state='accepted' AND observed=1").fetchone() is None:raise ValueError('Normal observation required')
        db.execute('INSERT INTO trials(priority,state) VALUES (?,?)',(priority,'sending'))
    return tag

def finish(path,manifest,mode,priority,state,receipt=None):
    if state not in ('accepted','failed','unknown') or (receipt is not None and (priority!='urgent' or state!='accepted' or not re.fullmatch('[A-Za-z0-9]{30}',receipt))) or (priority=='urgent' and state=='accepted' and receipt is None):raise ValueError('Invalid result')
    with store(path,manifest,mode) as (db,_):
        if db.execute("UPDATE trials SET state=?,receipt=? WHERE priority=? AND state='sending'",(state,receipt,priority)).rowcount!=1:raise ValueError('No claim')
