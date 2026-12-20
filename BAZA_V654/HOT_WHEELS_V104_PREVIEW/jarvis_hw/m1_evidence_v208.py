"""Offline, ordered acceptance declarations. Not proof of delivery or provider authorization."""
import hashlib,json,platform,re,sqlite3,stat,os
from pathlib import Path
from contextlib import closing
from datetime import datetime,timezone

STEPS=(('isolate',('manifest_checked','isolated_copy')),('demo',('offline_simulation_ok',)),('push-normal',('separate_consent','provider_accepted','seen','heard','locked_screen')),('push-urgent',('separate_consent','provider_accepted','seen','heard','locked_screen','ack_on_phone','receipt_acknowledged')),('ebay-probe',('separate_consent','authorized_read','response_received','listing_verified')),('listing-v139',('separate_consent','fresh_listing','seen','heard')))
BLOCKERS=('login','credentials','network','device','permission','source','integrity','not_observed','other')

def encode(x):return json.dumps(x,sort_keys=True,separators=(',',':'),ensure_ascii=True).encode()
def sha(x):return hashlib.sha256(encode(x)).hexdigest()
def valid_hash(h):return isinstance(h,str) and re.fullmatch('[a-f0-9]{64}',h) is not None

def start(path,release_hash,*,mode='simulation'):
    if not valid_hash(release_hash) or mode not in ('simulation','operator_declaration'):raise ValueError('Invalid session')
    if mode=='operator_declaration' and (platform.system(),platform.machine())!=('Darwin','arm64'):raise ValueError('Physical declaration requires local Apple Silicon runtime')
    p=Path(path);fd=os.open(p,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600);os.close(fd)
    meta=dict(schema=208,mode=mode,release_hash=release_hash,system=platform.system(),architecture=platform.machine())
    with closing(sqlite3.connect(p)) as db, db:
        db.execute('CREATE TABLE meta (body TEXT NOT NULL)');db.execute('INSERT INTO meta VALUES (?)',(encode(meta).decode(),))
        db.execute('CREATE TABLE events (seq INTEGER PRIMARY KEY, body TEXT NOT NULL, hash TEXT NOT NULL)')
    return status(p)

def _connect(path,readonly=False):
    p=Path(path)
    if p.is_symlink() or not stat.S_ISREG(p.stat().st_mode) or p.stat().st_mode&0o077:raise ValueError('Private regular ledger required')
    return sqlite3.connect(p.resolve().as_uri()+('?mode=ro' if readonly else '?mode=rw'),uri=True)

def _validate_event(event,i,prev,mode):
    if i>=len(STEPS) or set(event)!= {'step','result','checks','blocker','utc','previous','mode'} or event['step']!=STEPS[i][0] or event['previous']!=prev or event['mode']!=mode:raise ValueError('Invalid event order or chain')
    dt=datetime.fromisoformat(event['utc']);
    if dt.tzinfo is None or dt.utcoffset()!=timezone.utc.utcoffset(dt):raise ValueError('Invalid time')
    if event['result'] not in ('pass','fail','blocked') or type(event['checks']) is not dict or set(event['checks'])-set(STEPS[i][1]) or any(type(v) is not bool for v in event['checks'].values()):raise ValueError('Invalid checks')
    if event['result']=='pass':
        if set(event['checks'])!=set(STEPS[i][1]) or not all(event['checks'].values()) or event['blocker'] is not None:raise ValueError('Missing confirmation')
    elif event['blocker'] not in BLOCKERS:raise ValueError('Reason required')

def _read(db):
    rows=db.execute('SELECT body FROM meta').fetchall()
    if len(rows)!=1:raise ValueError('Invalid meta')
    meta=json.loads(rows[0][0]);
    if set(meta)!= {'schema','mode','release_hash','system','architecture'} or meta['schema']!=208 or meta['mode'] not in ('simulation','operator_declaration') or not valid_hash(meta['release_hash']):raise ValueError('Invalid meta')
    if meta['mode']=='operator_declaration' and (meta['system'],meta['architecture'])!=('Darwin','arm64'):raise ValueError('Invalid platform')
    prev=sha(meta);events=[]
    for i,(seq,body,h) in enumerate(db.execute('SELECT seq,body,hash FROM events ORDER BY seq')):
        if seq!=i+1 or (events and events[-1]['result']!='pass'):raise ValueError('Invalid sequence')
        event=json.loads(body);_validate_event(event,i,prev,meta['mode'])
        if h!=sha(event):raise ValueError('Invalid hash')
        prev=h;events.append(event)
    return meta,events,prev

def _summary(meta,events,head):
    n=len(events);stopped=bool(events and events[-1]['result']!='pass');done=n==len(STEPS) and not stopped
    return dict(mode=meta['mode'],release_hash=meta['release_hash'],events=events,head=head,next_step=None if stopped or done else STEPS[n][0],stopped=stopped,sequence_complete=done,physical_verified=False,provider_verified=False,network_used=False,notification_sent=False,scope='operator declarations only; simulation is not physical evidence')

def status(path,expected_head=None):
    with closing(_connect(path,readonly=True)) as db, db:
        db.execute('BEGIN');result=_summary(*_read(db))
        if expected_head is not None and (not valid_hash(expected_head) or result['head']!=expected_head):raise ValueError('Head mismatch')
        return result

def record(path,step,result,checks,*,blocker=None,release_hash):
    with closing(_connect(path)) as db, db:
        db.execute('BEGIN IMMEDIATE');meta,events,head=_read(db)
        if release_hash!=meta['release_hash']:raise ValueError('Wrong release')
        if meta['mode']=='operator_declaration' and (platform.system(),platform.machine())!=('Darwin','arm64'):raise ValueError('Physical declaration requires local Apple Silicon runtime')
        if events and events[-1]['result']!='pass':raise ValueError('Session stopped; new session required')
        event=dict(step=step,result=result,checks=checks,blocker=blocker,utc=datetime.now(timezone.utc).isoformat(),previous=head,mode=meta['mode'])
        _validate_event(event,len(events),head,meta['mode']);h=sha(event)
        db.execute('INSERT INTO events VALUES (?,?,?)',(len(events)+1,encode(event).decode(),h));return _summary(meta,events+[event],h)
