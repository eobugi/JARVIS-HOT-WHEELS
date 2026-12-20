"""Bounded, offline forensic snapshot of an explicitly stopped V147 session.
No repair, restart or live transport. Caller must have stopped all writers.
"""
import os,re,stat,sqlite3,tempfile
from pathlib import Path
from contextlib import closing
from .monitor_config_v140 import private_dir,private_file,validate
from .capture_record_v145 import LIMIT
from .capture_audit_v148 import audit
from .monitor_recovery_v240 import inspect
from .durable_schedule_v143 import APP_ID
from .workflow import digest
from .transfer import encoded
DB_LIMIT=2*1024*1024
CAP_RE=re.compile(r'captures/00(?:0[1-9]|1[0-9]|20)\.json\Z')
DB='schedule.sqlite'

def read_private(path,limit):
    p=private_file(path)
    with os.fdopen(os.open(p,os.O_RDONLY|os.O_NOFOLLOW),'rb') as f:
        a=os.fstat(f.fileno())
        if not stat.S_ISREG(a.st_mode) or a.st_uid!=os.getuid() or a.st_mode&0o077 or a.st_nlink!=1 or a.st_size>limit:raise ValueError('Unsafe evidence')
        b=f.read(limit+1);z=os.fstat(f.fileno())
    if len(b)>limit or len(b)!=a.st_size or (a.st_dev,a.st_ino,a.st_size,a.st_mtime_ns,a.st_ctime_ns)!=(z.st_dev,z.st_ino,z.st_size,z.st_mtime_ns,z.st_ctime_ns) or (p.lstat().st_dev,p.lstat().st_ino)!=(z.st_dev,z.st_ino):raise ValueError('Evidence changed')
    return b

def inventory(directory):
    d=private_dir(directory)
    if any(os.path.lexists(d/(DB+x)) for x in ('-wal','-shm','-journal')):raise ValueError('SQLite sidecar present; preserve originals')
    c=private_dir(d/'captures');out={DB:read_private(d/DB,DB_LIMIT)}
    for p in sorted(c.iterdir()):
        n='captures/'+p.name
        if not CAP_RE.fullmatch(n):raise ValueError('Unexpected capture')
        out[n]=read_private(p,LIMIT)
    if any(os.path.lexists(d/(DB+x)) for x in ('-wal','-shm','-journal')):raise ValueError('SQLite sidecar appeared')
    return out

def fingerprint(files):return digest(encoded({n:digest(b) for n,b in files.items()}))

def logical_check(cfg,files):
    validate(cfg)
    if DB not in files or len(files)>21 or any(n!=DB and not CAP_RE.fullmatch(n) for n in files):raise ValueError('Evidence inventory')
    if any(type(b) is not bytes or len(b)>(DB_LIMIT if n==DB else LIMIT) for n,b in files.items()):raise ValueError('Evidence size')
    # Audit only a temporary private copy, never write to the source database.
    with tempfile.TemporaryDirectory(prefix='jarvis-sqlite-evidence-') as tmp:
        d=Path(tmp);(d/'captures').mkdir(mode=0o700)
        for n,b in files.items():
            with os.fdopen(os.open(d/n,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600),'wb') as f:f.write(b)
        with closing(sqlite3.connect((d/DB).as_uri()+'?mode=ro',uri=True,timeout=1)) as db:
            db.execute('PRAGMA trusted_schema=OFF');db.execute('PRAGMA query_only=ON')
            if db.execute('PRAGMA application_id').fetchone()!=(APP_ID,):raise ValueError('Wrong DB')
            if db.execute("SELECT type,name FROM sqlite_master WHERE name NOT LIKE 'sqlite_%' ORDER BY name").fetchall()!=[('table','reads'),('table','schedule')]:raise ValueError('Unexpected schema')
            for table,columns in [('reads',['n','at','state']),('schedule',['id','config','started','stopped'])]:
                if [r[1] for r in db.execute('PRAGMA table_info('+table+')')]!=columns:raise ValueError('Wrong columns')
            if db.execute('PRAGMA integrity_check').fetchall()!=[('ok',)]:raise ValueError('SQLite integrity')
        a=audit(cfg,d)
        if not a['ok'] or not a['stopped'] or any(r[2]=='reserved' for r in a['reads']):raise ValueError('Not stopped and consistent')
        return dict(reads=len(a['reads']),committed=len(a['records']),remaining=cfg['max_reads']-len(a['reads']),unresolved=a['unresolved'],stopped=True,integrity=True)

def snapshot(cfg,directory,expected,*,quiescent=False):
    if quiescent is not True:raise ValueError('Explicit offline declaration required')
    files=inventory(directory)
    before=inspect(cfg,directory)
    if before['snapshot_sha256']!=expected or before['state']!='stopped' or before['issues'] or any(r[2]=='reserved' for r in before['reads']):raise ValueError('Stop/diagnose session first')
    summary=logical_check(cfg,files)
    if inspect(cfg,directory)!=before or inventory(directory)!=files:raise ValueError('Source changed')
    if summary['reads']!=len(before['reads']) or summary['committed']!=len(before['committed']) or summary['remaining']!=before['remaining']:raise ValueError('Snapshot mismatch')
    return files,summary
