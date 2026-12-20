"""Private, immutable capture envelopes for a single bounded Browse read."""
import base64,json,os,re,stat,tempfile
from pathlib import Path
from .monitor_config_v140 import validate,private_dir,private_file,unique
from .reviewed_auction_v130 import _json,MAX_RAW
from .ebay_browse_v128 import parse
from .auction_watch_v119 import timestamp
from .transfer import encoded
from .workflow import digest
SCHEMA='jarvis-scheduled-capture-v145'
LIMIT=100000

def build(cfg,n,started,finished,result,*,mode):
    key=validate(cfg)
    if type(n) is not int or not 1<=n<=cfg['max_reads'] or mode not in ('fixture','authorized_read'):raise ValueError('Capture identity')
    if not isinstance(result,dict) or result.get('state')!='received':raise ValueError('No capture')
    raw=result['raw'];cap=result['captured_at'];a,b,c=map(timestamp,(started,cap,finished))
    if not a<=b<=c or (c-a).total_seconds()>120:raise ValueError('Capture time')
    data=_json(raw)
    if not isinstance(data,dict) or ('itemSummaries' not in data and (type(data.get('total')) is not int or data['total']!=0)):raise ValueError('Unconfirmed empty response')
    parsed=parse(data);h=digest(raw)
    if result.get('raw_sha256')!=h:raise ValueError('Raw hash')
    return dict(schema=SCHEMA,config_sha256=key,number=n,started_at=started,captured_at=cap,finished_at=finished,raw_sha256=h,raw_b64=base64.b64encode(raw).decode(),mode=mode,rows=len(parsed['rows']),skipped=parsed['skipped'],has_next=parsed['has_next'],source_authenticated=False,prices_are_sold=False)

def verify(cfg,record):
    if not isinstance(record,dict) or record.get('schema')!=SCHEMA:raise ValueError('Capture schema')
    b=record['raw_b64']
    if not isinstance(b,str) or len(b)>4*((MAX_RAW+2)//3):raise ValueError('Capture size')
    raw=base64.b64decode(b,validate=True)
    expected=build(cfg,record['number'],record['started_at'],record['finished_at'],dict(state='received',raw=raw,captured_at=record['captured_at'],raw_sha256=record['raw_sha256']),mode=record['mode'])
    if expected!=record or type(record['rows']) is not int or type(record['skipped']) is not int or any(type(record[k]) is not bool for k in ('has_next','source_authenticated','prices_are_sold')):raise ValueError('Capture mismatch')
    return parse(_json(raw))

def path_for(directory,n):
    if type(n) is not int or not 1<=n<=20:raise ValueError('Capture number')
    return private_dir(directory)/f'{n:04d}.json'

def save(directory,cfg,record):
    verify(cfg,record);p=path_for(directory,record['number']);payload=encoded(record)+b'\n'
    if len(payload)>LIMIT:raise ValueError('Capture size')
    fd,tmp=tempfile.mkstemp(prefix='.capture-',dir=p.parent)
    try:
        with os.fdopen(fd,'wb') as f:
            f.write(payload);f.flush();os.fsync(f.fileno())
        os.link(tmp,p,follow_symlinks=False)
    finally:
        os.unlink(tmp)
    fd=os.open(p.parent,os.O_RDONLY|os.O_DIRECTORY)
    try:os.fsync(fd)
    finally:os.close(fd)
    return digest(payload)

def load(directory,cfg,n):
    p=private_file(path_for(directory,n))
    with os.fdopen(os.open(p,os.O_RDONLY|os.O_NOFOLLOW),'rb') as f:
        s=os.fstat(f.fileno())
        if not stat.S_ISREG(s.st_mode) or s.st_mode&0o077 or s.st_uid!=os.getuid() or s.st_nlink!=1:raise ValueError('Private capture required')
        raw=f.read(LIMIT+1)
    if len(raw)>LIMIT:raise ValueError('Capture size')
    record=json.loads(raw,object_pairs_hook=unique);verify(cfg,record)
    if record['number']!=n or raw!=encoded(record)+b'\n':raise ValueError('Capture identity or bytes')
    return record
