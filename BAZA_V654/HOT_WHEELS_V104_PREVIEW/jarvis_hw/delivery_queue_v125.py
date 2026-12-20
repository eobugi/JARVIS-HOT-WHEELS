"""Separate delivery outbox. A crash or uncertain POST never triggers automatic replay."""
import sqlite3,json,os
from pathlib import Path
from .transfer import hash_ok
from contextlib import contextmanager
from .auction_state_v122 import audit
from .auction_watch_v119 import timestamp
from .transfer import encoded

SCHEMA_SQL='CREATE TABLE outbox (id TEXT PRIMARY KEY, payload BLOB NOT NULL, state TEXT NOT NULL, attempts INTEGER NOT NULL, changed TEXT NOT NULL, next_at TEXT, provider_id TEXT, note TEXT)'

def identity(path):
    p=Path(path)
    if p.is_symlink() or not p.is_file():raise ValueError('Outbox missing or not a regular file')
    st=p.stat()
    return st.st_dev,st.st_ino

@contextmanager
def db(path, *, initialize=False, expected_identity=None):
    p=Path(path)
    if p.is_symlink():raise ValueError('Outbox symlink')
    existed=p.exists()
    before=identity(p) if existed else None
    if expected_identity is not None and before!=expected_identity:raise ValueError('Outbox replaced')
    if not existed and not initialize:raise ValueError('Outbox missing')
    # Only sync may create a new outbox. Existing files are never silently recreated.
    if not existed:
        fd=os.open(p,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600);os.close(fd)
        before=identity(p)
    c=sqlite3.connect(p.absolute().as_uri()+'?mode=rw',uri=True,timeout=5,isolation_level=None)
    try:
        c.execute('PRAGMA trusted_schema=OFF')
        c.execute('BEGIN IMMEDIATE')
        if identity(p)!=before:raise ValueError('Outbox replaced')
        app=c.execute('PRAGMA application_id').fetchone()[0]
        objects=c.execute("SELECT type,name,tbl_name,sql FROM sqlite_master ORDER BY name").fetchall()
        if not existed and app==0 and not objects:
            c.execute('PRAGMA application_id=1246254389');c.execute(SCHEMA_SQL)
        elif app!=1246254389 or objects!=[('table','outbox','outbox',SCHEMA_SQL),('index','sqlite_autoindex_outbox_1','outbox',None)]:raise ValueError('Not a V125 outbox')
        yield c
        if identity(p)!=before:raise ValueError('Outbox replaced')
        c.commit()
    except BaseException:c.rollback();raise
    finally:c.close()

def sync(path,journal,now):
    timestamp(now);a=audit(journal);added=0
    if any(timestamp(i['as_of'])>timestamp(now) for i in a['intents']):raise ValueError('Future intent')
    with db(path,initialize=True) as c:
        existing=checked_rows(c)
        intents={i['event_id']:i for i in a['intents']}
        if any(intents.get(r['id'])!=r['intent'] for r in existing):raise ValueError('Outbox not consistent with journal')
        for intent in a['intents']:
            if timestamp(intent['as_of'])>timestamp(now):raise ValueError('Future intent')
            raw=encoded(intent);old=c.execute('SELECT payload FROM outbox WHERE id=?',(intent['event_id'],)).fetchone()
            if old:
                if old[0]!=raw:raise ValueError('Conflicting intent')
            else:
                c.execute('INSERT INTO outbox VALUES (?,?,?,0,?,NULL,NULL,NULL)',(intent['event_id'],raw,'pending',now));added+=1
    return added

def checked_rows(c):
    out=[];providers=set()
    for k,raw,state,n,changed,next_at,provider,note in c.execute('SELECT * FROM outbox ORDER BY id'):
        try: intent=json.loads(raw)
        except (ValueError,TypeError,RecursionError) as e:raise ValueError('Invalid outbox payload') from e
        if not hash_ok(k) or not isinstance(raw,bytes) or not isinstance(intent,dict) or intent.get('event_id')!=k or encoded(intent)!=raw:raise ValueError('Invalid outbox intent')
        if state not in ('pending','sending','retry','accepted','acknowledged','unknown','failed','expired') or type(n) is not int or n<0 or (state=='pending')!=(n==0):raise ValueError('Invalid outbox state')
        if timestamp(changed)<timestamp(intent.get('as_of')):raise ValueError('Outbox time')
        if (state in ('accepted','acknowledged'))!=(isinstance(provider,str) and bool(provider)) or (provider is not None and (not isinstance(provider,str) or not provider)):raise ValueError('Invalid provider ID')
        if provider is not None:
            if provider in providers:raise ValueError('Duplicate provider ID')
            providers.add(provider)
        if (state=='retry')!=(next_at is not None) or (next_at is not None and timestamp(next_at)<=timestamp(changed)):raise ValueError('Invalid retry time')
        if note is not None and not isinstance(note,str):raise ValueError('Invalid note')
        out.append(dict(id=k,intent=intent,state=state,attempts=n,changed=changed,next_at=next_at,provider_id=provider,note=note))
    return out

def rows(path):
    with db(path) as c:return checked_rows(c)

def claim(path,event_id,now,*,expected=None,expected_identity=None):
    t=timestamp(now)
    with db(path,expected_identity=expected_identity) as c:
        current=next((x for x in checked_rows(c) if x['id']==event_id),None)
        if expected is not None and current!=expected:raise ValueError('Outbox changed before claim')
        r=c.execute('SELECT state,attempts,changed,next_at FROM outbox WHERE id=?',(event_id,)).fetchone()
        if not r or r[0] not in ('pending','retry') or t<timestamp(r[2]) or (r[3] and t<timestamp(r[3])):return False
        c.execute("UPDATE outbox SET state='sending',attempts=attempts+1,changed=?,next_at=NULL WHERE id=?",(now,event_id));return True

def finish(path,event_id,now,state,*,provider_id=None,note=None,next_at=None,expected=None,expected_identity=None):
    t=timestamp(now)
    if state not in ('accepted','unknown','failed','retry','expired'):raise ValueError('Invalid outcome')
    if (state=='accepted')!=(isinstance(provider_id,str) and bool(provider_id)) or (provider_id is not None and (not isinstance(provider_id,str) or not provider_id)) or (state=='retry')!=(next_at is not None) or (note is not None and not isinstance(note,str)):raise ValueError('Invalid metadata')
    if next_at and timestamp(next_at)<=t:raise ValueError('Invalid retry time')
    with db(path,expected_identity=expected_identity) as c:
        current=next((x for x in checked_rows(c) if x['id']==event_id),None)
        if expected is not None and current!=expected:raise ValueError('Outbox claim changed; do not retry')
        r=c.execute('SELECT state,changed FROM outbox WHERE id=?',(event_id,)).fetchone()
        if not r or r[0]!='sending' or t<timestamp(r[1]):raise ValueError('Not a current claim')
        c.execute('UPDATE outbox SET state=?,changed=?,next_at=?,provider_id=?,note=? WHERE id=?',(state,now,next_at,provider_id,note,event_id))
        checked_rows(c)

def acknowledge(path,event_id,now,receipt):
    if not isinstance(receipt,str) or not receipt:raise ValueError('Receipt required')
    t=timestamp(now)
    with db(path) as c:
        checked_rows(c)
        r=c.execute('SELECT state,provider_id,changed FROM outbox WHERE id=?',(event_id,)).fetchone()
        if not r or r[0]!='accepted' or r[1]!=receipt or t<timestamp(r[2]):raise ValueError('Receipt mismatch')
        c.execute("UPDATE outbox SET state='acknowledged',changed=? WHERE id=?",(now,event_id))
