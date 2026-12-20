"""Private one-read acceptance ledger. A reserved attempt is never retried."""
import os,re,sqlite3
from pathlib import Path
from contextlib import contextmanager, closing
from .monitor_config_v140 import private_dir,private_file
from .ebay_gate_v220 import query_text
from .reviewed_auction_v130 import _json
from .ebay_browse_v128 import parse
from .auction_watch_v119 import timestamp
from .workflow import digest
APP=1246254482
STATES=('received','empty','no_reviewable_rows','bad_request','token_rejected','access_denied','rate_limited','provider_unavailable','network_unknown','invalid_response')
SUCCESS=STATES[:3]

def create(path,manifest,mode,alarm_tag,query):
    if not isinstance(manifest,str) or not re.fullmatch('[a-f0-9]{64}',manifest) or mode not in ('local','simulation') or not isinstance(alarm_tag,str) or not re.fullmatch('[a-f0-9]{8}',alarm_tag):raise ValueError('Session identity')
    query_text(query);p=Path(path);private_dir(p.parent);os.close(os.open(p,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600))
    with closing(sqlite3.connect(p)) as db, db:
        db.execute(f'PRAGMA application_id={APP}');db.execute('CREATE TABLE trial (manifest TEXT, mode TEXT, alarm_tag TEXT, query TEXT, state TEXT, raw BLOB, captured_at TEXT, raw_sha TEXT)');db.execute('INSERT INTO trial VALUES (?,?,?,?,?,?,?,?)',(manifest,mode,alarm_tag,query,'new',None,None,None))

@contextmanager
def store(path,manifest,mode,ro=False):
    p=Path(path);private_dir(p.parent);private_file(p);db=sqlite3.connect(p.resolve().as_uri()+('?mode=ro' if ro else '?mode=rw'),uri=True,isolation_level=None,timeout=5)
    try:
        db.execute('BEGIN' if ro else 'BEGIN IMMEDIATE')
        rows=db.execute('SELECT * FROM trial').fetchall()
        if db.execute('PRAGMA application_id').fetchone()!=(APP,) or len(rows)!=1 or rows[0][:2]!=(manifest,mode):raise ValueError('Wrong ledger')
        row=rows[0];query_text(row[3]);s=row[4];raw,stamp,h=row[5:]
        if not isinstance(row[2],str) or not re.fullmatch('[a-f0-9]{8}',row[2]):raise ValueError('Invalid alarm tag')
        if s in SUCCESS:
            if digest(raw)!=h:raise ValueError('Capture hash mismatch')
            timestamp(stamp);data=_json(raw);parsed=parse(data)
            if 'itemSummaries' not in data and (type(data.get('total')) is not int or data['total']!=0):raise ValueError('Unconfirmed empty')
            expected='received' if parsed['rows'] else ('empty' if not parsed['skipped'] and data.get('total')==0 and not parsed['has_next'] else 'no_reviewable_rows')
            if s!=expected:raise ValueError('State mismatch')
        elif s not in ('new','reading',*STATES) or any(x is not None for x in (raw,stamp,h)):raise ValueError('Invalid state')
        yield db,row;db.commit()
    except BaseException:db.rollback();raise
    finally:db.close()

def check_session(path,manifest,mode,alarm_tag):
    with store(path,manifest,mode,True) as (_,row):
        if row[2]!=alarm_tag:raise ValueError("Wrong alarm session")

def claim(path,manifest,mode,alarm_tag):
    with store(path,manifest,mode) as (db,row):
        if row[2]!=alarm_tag or row[4]!='new':raise ValueError('Wrong alarm session or attempt already reserved')
        db.execute("UPDATE trial SET state='reading'");return row[3]

def finish(path,manifest,mode,result):
    s=result['state']
    if s not in STATES:raise ValueError('Unknown result')
    with store(path,manifest,mode) as (db,row):
        if row[4]!='reading':raise ValueError('No claim')
        if s in SUCCESS:
            raw,cap,h=(result[k] for k in ('raw','captured_at','raw_sha256'));data=_json(raw);parsed=parse(data);timestamp(cap)
            expected='received' if parsed['rows'] else ('empty' if not parsed['skipped'] and data.get('total')==0 and not parsed['has_next'] else 'no_reviewable_rows')
            if digest(raw)!=h or expected!=s or ('itemSummaries' not in data and (type(data.get('total')) is not int or data['total']!=0)):raise ValueError('Invalid result evidence')
        else:raw=cap=h=None
        db.execute('UPDATE trial SET state=?,raw=?,captured_at=?,raw_sha=?',(s,raw,cap,h))

def status(path,manifest,mode):
    with store(path,manifest,mode,True) as (_,r):
        parsed=parse(_json(r[5])) if r[4] in SUCCESS else None
        return dict(mode=mode,state=r[4],rows=len(parsed['rows']) if parsed else None,skipped=parsed['skipped'] if parsed else None,has_next=parsed['has_next'] if parsed else None,captured_at=r[6],raw_sha256=r[7],source_authenticated=False,prices_are_sold=False,notification_sent=False)

def capture(path,manifest,mode):
    with store(path,manifest,mode,True) as (_,r):
        if r[4]!='received':raise ValueError('No listings')
        return r[5],r[6]
