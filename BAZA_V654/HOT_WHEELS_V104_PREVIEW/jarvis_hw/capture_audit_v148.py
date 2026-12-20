"""Read-only reconciliation of V143 reservations and V145 capture files."""
import re,sqlite3
from contextlib import closing
from pathlib import Path
from .monitor_config_v140 import validate,private_dir,private_file
from .durable_schedule_v143 import APP_ID
from .capture_record_v145 import load
from .auction_watch_v119 import timestamp

def audit(cfg,directory):
    key=validate(cfg);d=private_dir(directory);captures=private_dir(d/'captures');p=private_file(d/'schedule.sqlite')
    with closing(sqlite3.connect(p.absolute().as_uri()+'?mode=ro',uri=True)) as db:
        db.execute('PRAGMA trusted_schema=OFF');db.execute('PRAGMA query_only=ON');db.execute('BEGIN')
        if db.execute('PRAGMA application_id').fetchone()[0]!=APP_ID or db.execute('PRAGMA quick_check').fetchall()!=[('ok',)]:raise ValueError('Invalid schedule')
        if db.execute("SELECT type,name FROM sqlite_master WHERE name NOT LIKE 'sqlite_%' ORDER BY name").fetchall()!=[('table','reads'),('table','schedule')]:raise ValueError('Unexpected schedule schema')
        meta=db.execute('SELECT config,started,stopped FROM schedule LIMIT 2').fetchall();reads=db.execute('SELECT n,at,state FROM reads ORDER BY n LIMIT 21').fetchall()
    if len(meta)!=1 or meta[0][0]!=key or meta[0][2] not in (0,1):raise ValueError('Schedule mismatch')
    files={};issues=[];records=[];last=timestamp(meta[0][1]);mode=None
    for p in captures.iterdir():
        if not re.fullmatch(r'00(?:0[1-9]|1[0-9]|20)\.json',p.name):issues.append('unexpected_capture_file');continue
        n=int(p.stem);files[n]=p
    if len(reads)>cfg['max_reads']:issues.append('read_budget_exceeded')
    for index,(n,at,state) in enumerate(reads,1):
        t=timestamp(at)
        if n!=index or t<last or (index>1 and (t-last).total_seconds()<cfg['interval_seconds']):issues.append('read_sequence')
        last=t
        if state not in ('received','reserved','unavailable'):issues.append('invalid_read_state')
        if state!='received' and index!=len(reads):issues.append('unresolved_prior_read')
        if n in files:
            try:
                rec=load(captures,cfg,n)
                if rec['started_at']!=at:raise ValueError('Reservation binding')
                if mode is not None and rec['mode']!=mode:raise ValueError('Mixed capture modes')
                mode=rec['mode']
                if records and timestamp(records[-1]['finished_at'])>t:raise ValueError('Overlapping captures')
                if state=='received':records.append(rec)
                else:issues.append('capture_without_committed_read')
            except (ValueError,OSError,KeyError,TypeError,OverflowError,RecursionError):issues.append('invalid_capture')
        elif state=='received':issues.append('missing_capture')
    if set(files)-{r[0] for r in reads}:issues.append('orphan_capture')
    return dict(ok=not issues,issues=issues,records=records,reads=reads,stopped=bool(meta[0][2]),mode=mode,unresolved=bool(reads and reads[-1][2]!='received'))
