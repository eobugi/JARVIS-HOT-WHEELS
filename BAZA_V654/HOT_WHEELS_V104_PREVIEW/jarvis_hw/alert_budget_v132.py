"""Persistent conservative dispatch budget; reserve before transport, including uncertain attempts."""
import sqlite3
from contextlib import contextmanager
from .auction_watch_v119 import timestamp

@contextmanager
def store(path):
    c=sqlite3.connect(path,timeout=5,isolation_level=None)
    try:
        c.execute('BEGIN IMMEDIATE');app=c.execute('PRAGMA application_id').fetchone()[0]
        tables={x[0] for x in c.execute("SELECT name FROM sqlite_master WHERE name NOT LIKE 'sqlite_%'")}
        if not tables and app==0:
            c.execute('PRAGMA application_id=1246254392');c.execute('CREATE TABLE attempts(seq INTEGER PRIMARY KEY, at TEXT NOT NULL, event TEXT NOT NULL)')
        elif app!=1246254392 or tables!={'attempts'}:raise ValueError('Not dispatch budget')
        yield c;c.commit()
    except BaseException:c.rollback();raise
    finally:c.close()

def reserve(path,event,now,*,max_per_hour=10,min_spacing=5):
    if not isinstance(event,str) or not 1<=len(event)<=128 or type(max_per_hour) is not int or not 1<=max_per_hour<=100 or type(min_spacing) is not int or not 1<=min_spacing<=3600:raise ValueError('Budget config')
    t=timestamp(now)
    with store(path) as c:
        rows=c.execute('SELECT at FROM attempts ORDER BY seq DESC LIMIT 101').fetchall()
        ages=[(t-timestamp(r[0])).total_seconds() for r in rows]
        if any(a<0 for a in ages):raise ValueError('Clock rollback')
        recent=[a for a in ages if a<3600];delay=max(0,min_spacing-int(ages[0])) if ages else 0
        if len(recent)>=max_per_hour:delay=max(delay,3600-int(recent[max_per_hour-1]))
        if delay:return delay
        c.execute('INSERT INTO attempts(at,event) VALUES (?,?)',(now,event));return 0

def wrap(path,transport,*,max_per_hour=10,min_spacing=5):
    def deliver(payload):
        delay=reserve(path,payload['event_id'],payload['as_of'],max_per_hour=max_per_hour,min_spacing=min_spacing)
        if delay:return dict(state='rejected_retry',retry_after=delay)
        return transport(payload)
    return deliver
