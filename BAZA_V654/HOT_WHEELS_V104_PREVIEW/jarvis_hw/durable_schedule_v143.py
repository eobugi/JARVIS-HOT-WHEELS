"""Bounded persistent read schedule with claim before external read; no daemon or push."""
import sqlite3,os
from pathlib import Path
from contextlib import contextmanager
from .monitor_config_v140 import validate,private_dir,private_file
from .auction_watch_v119 import timestamp
APP_ID=1246254403
@contextmanager
def store(path,*,create=False):
    p=Path(path);private_dir(p.parent)
    if create:
        os.close(os.open(p,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600))
    private_file(p);db=sqlite3.connect(p.absolute().as_uri()+"?mode=rw",uri=True,timeout=5,isolation_level=None)
    try:
        db.execute('PRAGMA trusted_schema=OFF');db.execute('BEGIN IMMEDIATE');app=db.execute('PRAGMA application_id').fetchone()[0];tables={x[0] for x in db.execute("SELECT name FROM sqlite_master WHERE name NOT LIKE 'sqlite_%'")}
        if create and app==0 and not tables:
            db.execute(f'PRAGMA application_id={APP_ID}');db.execute('CREATE TABLE schedule(id INTEGER PRIMARY KEY CHECK(id=1), config TEXT NOT NULL, started TEXT NOT NULL, stopped INTEGER NOT NULL)');db.execute('CREATE TABLE reads(n INTEGER PRIMARY KEY, at TEXT NOT NULL, state TEXT NOT NULL)')
        elif app!=APP_ID or tables!={'schedule','reads'} or db.execute("SELECT type,name FROM sqlite_master WHERE name NOT LIKE 'sqlite_%' ORDER BY name").fetchall()!=[('table','reads'),('table','schedule')]:raise ValueError('Wrong schedule database')
        yield db;db.commit()
    except BaseException:db.rollback();raise
    finally:db.close()

def file_identity(path):
    p=private_file(path);s=p.lstat()
    return (s.st_dev,s.st_ino)

def require_identity(path,identity):
    if file_identity(path)!=identity:raise ValueError('Database identity changed')

def start(path,cfg,now,*,authorized=False):
    if authorized is not True:raise ValueError('Explicit schedule authorization required')
    key=validate(cfg);timestamp(now)
    if os.path.lexists(path):raise ValueError('Schedule already exists; no reset')
    with store(path,create=True) as db:
        if db.execute('SELECT 1 FROM schedule').fetchone():raise ValueError('Schedule already exists; no reset')
        db.execute('INSERT INTO schedule VALUES (1,?,?,0)',(key,now))

def stop(path):
    private_file(path)
    with store(path) as db:
        if db.execute('UPDATE schedule SET stopped=1 WHERE id=1').rowcount!=1:raise ValueError('Missing schedule')

def tick(path,cfg,now,*,read,authorized=False):
    if authorized is not True:raise ValueError('Explicit read authorization required')
    key=validate(cfg);t=timestamp(now);identity=file_identity(path)
    with store(path) as db:
        row=db.execute('SELECT config,started,stopped FROM schedule WHERE id=1').fetchone()
        if not row or row[0]!=key or row[2] not in (0,1):raise ValueError('Config changed or missing schedule')
        if row[2]:return 'stopped'
        if t<timestamp(row[1]):return 'clock_blocked'
        rows=db.execute('SELECT n,at,state FROM reads ORDER BY n LIMIT 21').fetchall()
        count=len(rows);previous=timestamp(row[1])
        if count>cfg['max_reads']:raise ValueError('Read budget exceeded')
        for i,(n,at,state) in enumerate(rows,1):
            rt=timestamp(at)
            if n!=i or rt<previous or (i>1 and (rt-previous).total_seconds()<cfg['interval_seconds']) or state not in ('received','reserved','unavailable') or (i<count and state!='received'):
                raise ValueError('Invalid reservation sequence')
            previous=rt
        if count:
            if rows[-1][2]!='received':return 'previous_read_unresolved'
            if (t-previous).total_seconds()<cfg['interval_seconds']:return 'not_due'
        if count>=cfg['max_reads']:return 'complete'
        n=count+1;db.execute('INSERT INTO reads VALUES (?,?,?)',(n,now,'reserved'));require_identity(path,identity)
    try:result=read(cfg['query'])
    except Exception:result={}
    state='received' if isinstance(result,dict) and result.get('state')=='received' else 'unavailable'
    require_identity(path,identity)
    with store(path) as db:
        require_identity(path,identity)
        current=db.execute('SELECT config,started,stopped FROM schedule WHERE id=1').fetchone()
        if current is None or current[:2]!=row[:2] or current[2] not in (0,1):raise ValueError('Schedule changed')
        if db.execute('SELECT n,at,state FROM reads ORDER BY n LIMIT 21').fetchall()!=rows+[(n,now,'reserved')]:raise ValueError('Reservation changed')
        if db.execute('UPDATE reads SET state=? WHERE n=? AND at=? AND state=\'reserved\'',(state,n,now)).rowcount!=1:raise ValueError('Reservation lost')
    return state
