"""Dedicated local SQLite journal: atomic commit, deterministic replay, no notification sending."""
import json,sqlite3
from pathlib import Path
from .auction_source_v120 import verify
from .auction_alert_v121 import plan,validate_profile
from .auction_watch_v119 import timestamp
from .transfer import encoded
from .workflow import digest

APP_ID=0x4A485734
MAX_RUNS=500
MAX_JOURNAL_BYTES=128*1024*1024
TABLES={'meta','runs'}

def _open(path, *, initialize=False):
    c=sqlite3.connect(path if initialize else Path(path).resolve().as_uri()+'?mode=ro',uri=not initialize,timeout=5,isolation_level=None)
    try:
        c.execute('BEGIN IMMEDIATE' if initialize else 'BEGIN')
        app=c.execute('PRAGMA application_id').fetchone()[0]
        version=c.execute('PRAGMA user_version').fetchone()[0]
        tables={x[0] for x in c.execute("SELECT name FROM sqlite_master WHERE name NOT LIKE 'sqlite_%'")}
        if initialize and not tables and app==version==0:
            c.execute('CREATE TABLE meta (k TEXT PRIMARY KEY, v TEXT NOT NULL)')
            c.execute('CREATE TABLE runs (seq INTEGER PRIMARY KEY, payload BLOB NOT NULL, sha TEXT NOT NULL UNIQUE)')
            c.execute(f'PRAGMA application_id={APP_ID}');c.execute('PRAGMA user_version=1')
        elif app!=APP_ID or version!=1 or tables!=TABLES:raise ValueError('Not a V122 journal')
        return c
    except BaseException:c.rollback();c.close();raise

def _audit(c):
    count,size=c.execute('SELECT count(*),coalesce(sum(length(payload)),0) FROM runs').fetchone()
    if count>MAX_RUNS or size>MAX_JOURNAL_BYTES:raise ValueError('Journal capacity exceeded')
    rows=c.execute('SELECT seq,payload,sha FROM runs ORDER BY seq').fetchall()
    meta=dict(c.execute('SELECT k,v FROM meta'))
    if len(rows)>MAX_RUNS or set(meta)!=(set() if not rows else {'profile','source'}):raise ValueError('Journal metadata mismatch')
    profile=json.loads(meta['profile']) if rows else None
    last=None;prior=[];head=None;records=[]
    for i,(seq,raw,sha) in enumerate(rows,1):
        if seq!=i or not isinstance(raw,bytes) or digest(raw)!=sha:raise ValueError('Journal integrity mismatch')
        rec=json.loads(raw);s=verify(rec['packet'])
        if s['source']!=meta['source'] or (last and (timestamp(s['captured_at'])<=timestamp(last['packet']['snapshot']['captured_at']) or timestamp(rec['as_of'])<=timestamp(last['as_of']))):raise ValueError('Journal sequence mismatch')
        expected=dict(packet=rec['packet'],as_of=rec['as_of'],previous_sha256=head,result=plan(s,profile,rec['as_of'],last['packet']['snapshot'] if last else None,prior))
        if encoded(expected)!=raw:raise ValueError('Journal replay mismatch')
        prior.extend(expected['result']['intents']);last=rec;head=sha;records.append(dict(seq=seq,sha256=sha,record=rec))
    return dict(profile=profile,source=meta.get('source'),head_sha256=head,runs=records,intents=prior,external_authentication=False)

def audit(path, *, expected_head=None):
    if not Path(path).is_file():raise ValueError('Journal missing')
    c=_open(path)
    try:
        result=_audit(c)
        if expected_head is not None and result['head_sha256']!=expected_head:raise ValueError('Journal head differs from externally saved checkpoint')
        return result
    finally:c.rollback();c.close()

def ingest(path,packet,profile,as_of):
    s=verify(packet);validate_profile(profile);timestamp(as_of)
    c=_open(path,initialize=True)
    try:
        a=_audit(c);runs=a['runs'];last=runs[-1]['record'] if runs else None
        if last:
            if a['profile']!=profile or a['source']!=s['source']:raise ValueError('Profile or source change requires separate journal')
            if last['packet']==packet and last['as_of']==as_of:
                c.commit();return dict(replayed=True,sha256=a['head_sha256'],result=last['result'])
            if timestamp(s['captured_at'])<=timestamp(last['packet']['snapshot']['captured_at']) or timestamp(as_of)<=timestamp(last['as_of']):raise ValueError('Out-of-order or conflicting capture')
        if len(runs)>=MAX_RUNS:raise ValueError('Journal capacity reached; preserve and review before rollover')
        result=plan(s,profile,as_of,last['packet']['snapshot'] if last else None,a['intents'])
        rec=dict(packet=packet,as_of=as_of,previous_sha256=a['head_sha256'],result=result);raw=encoded(rec);sha=digest(raw)
        if c.execute('SELECT coalesce(sum(length(payload)),0) FROM runs').fetchone()[0]+len(raw)>MAX_JOURNAL_BYTES:raise ValueError('Journal byte capacity reached')
        if not last:c.executemany('INSERT INTO meta VALUES (?,?)',[('profile',encoded(profile).decode()),('source',s['source'])])
        c.execute('INSERT INTO runs VALUES (?,?,?)',(len(runs)+1,raw,sha));c.commit()
        return dict(replayed=False,sha256=sha,result=result)
    except BaseException:c.rollback();raise
    finally:c.close()
