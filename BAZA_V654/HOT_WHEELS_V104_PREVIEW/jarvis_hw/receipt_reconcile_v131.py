"""Durable minimum poll interval, bind service receipt to urgent accepted event only."""
import sqlite3,re
from contextlib import contextmanager
from .auction_watch_v119 import timestamp
from . import delivery_queue_v125 as q

@contextmanager
def store(path):
    c=sqlite3.connect(path,timeout=5,isolation_level=None)
    try:
        c.execute('BEGIN IMMEDIATE');app=c.execute('PRAGMA application_id').fetchone()[0]
        tables={x[0] for x in c.execute("SELECT name FROM sqlite_master WHERE name NOT LIKE 'sqlite_%'")}
        if not tables and app==0:
            c.execute('PRAGMA application_id=1246254391');c.execute('CREATE TABLE polls(event TEXT PRIMARY KEY, receipt TEXT UNIQUE NOT NULL, polled TEXT NOT NULL, state TEXT NOT NULL)')
        elif app!=1246254391 or tables!={'polls'}:raise ValueError('Not receipt journal')
        yield c;c.commit()
    except BaseException:c.rollback();raise
    finally:c.close()

def reconcile(path,outbox,event_id,now,poll):
    t=timestamp(now);rows={x['id']:x for x in q.rows(outbox)};e=rows.get(event_id)
    if not e or e['state'] not in ('accepted','acknowledged') or e['intent']['priority']!='urgent':raise ValueError('Not accepted urgent event')
    receipt=e['provider_id']
    if not isinstance(receipt,str) or not re.fullmatch(r'[A-Za-z0-9]{30}',receipt) or t<timestamp(e['changed']):raise ValueError('Invalid receipt/time')
    with store(path) as c:
        old=c.execute('SELECT receipt,polled,state FROM polls WHERE event=?',(event_id,)).fetchone()
        if old and old[0]!=receipt:raise ValueError('Receipt changed')
        if old and old[2]=='acknowledged':
            if e['state']=='accepted':q.acknowledge(outbox,event_id,now,receipt)
            return 'acknowledged'
        if e['state']=='acknowledged':return 'local_ack_unverified'
        if old and old[2]=='expired':return 'expired'
        if old and (t-timestamp(old[1])).total_seconds()<5:return 'throttled'
        c.execute('INSERT INTO polls VALUES (?,?,?,?) ON CONFLICT(event) DO UPDATE SET polled=excluded.polled,state=excluded.state',(event_id,receipt,now,'unknown'))
    try:reply=poll(receipt)
    except Exception:reply={}
    state=reply.get('state') if isinstance(reply,dict) and reply.get('receipt')==receipt else 'unknown'
    if state not in ('acknowledged','expired','pending'):state='unknown'
    with store(path) as c:
        updated=c.execute('UPDATE polls SET state=? WHERE event=? AND polled=? AND receipt=?',(state,event_id,now,receipt)).rowcount
        if updated!=1:return 'superseded'
    if state=='acknowledged':q.acknowledge(outbox,event_id,now,receipt)
    return state
