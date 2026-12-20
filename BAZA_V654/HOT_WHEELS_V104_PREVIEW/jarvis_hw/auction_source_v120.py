"""Strict offline CSV import with original-byte evidence. No network or source authentication."""
import base64,csv,io,re
from .auction_watch_v119 import snapshot,timestamp
from .transfer import encoded
from .workflow import digest

FIELDS=('id','title','format','status','currency','bid_cents','shipping_cents','declared_quantity','ends_at')
MAX_BYTES=4*1024*1024
SOURCES=('manual_review','authorized_export','synthetic_fixture')

def _number(s):
    if s=='':return None
    if not re.fullmatch(r'0|[1-9][0-9]{0,8}',s):raise ValueError('Expected unsigned decimal integer or blank')
    return int(s)

def parse(raw,captured_at,source):
    if not isinstance(raw,bytes) or not 0<len(raw)<=MAX_BYTES or b'\x00' in raw:raise ValueError('Invalid CSV bytes')
    if source not in SOURCES:raise ValueError('Explicit source required')
    timestamp(captured_at)
    reader=csv.reader(io.StringIO(raw.decode('utf-8-sig'),newline=''),strict=True)
    rows=[]
    try:
        if tuple(next(reader,()))!=FIELDS:raise ValueError('Exact CSV header required')
        for line in reader:
            if len(line)!=len(FIELDS) or len(rows)>=5000:raise ValueError('CSV shape or row limit')
            r=dict(zip(FIELDS,line));r['url']='https://www.ebay.de/itm/'+r['id']
            for k in ('bid_cents','shipping_cents','declared_quantity'):r[k]=_number(r[k])
            r['ends_at']=r['ends_at'] or None;rows.append(r)
    except csv.Error as e:raise ValueError('Malformed CSV') from e
    result=dict(schema='jarvis-auction-snapshot-v119',captured_at=captured_at,source=source,rows=rows)
    snapshot(result);return result

def pack(raw,captured_at,source):
    s=parse(raw,captured_at,source)
    return dict(schema='jarvis-auction-source-v120',raw_b64=base64.b64encode(raw).decode('ascii'),raw_sha256=digest(raw),snapshot=s,snapshot_sha256=digest(encoded(s)),source_verified=False)

def verify(packet):
    if not isinstance(packet,dict) or set(packet)!={'schema','raw_b64','raw_sha256','snapshot','snapshot_sha256','source_verified'} or packet['schema']!='jarvis-auction-source-v120' or packet['source_verified'] is not False:raise ValueError('Source packet schema')
    b=packet['raw_b64'];s=packet['snapshot']
    if not isinstance(b,str) or len(b)>4*((MAX_BYTES+2)//3):raise ValueError('Encoded size limit')
    try:raw=base64.b64decode(b,validate=True)
    except (ValueError,TypeError) as e:raise ValueError('Invalid base64') from e
    if not isinstance(s,dict):raise ValueError('Invalid snapshot')
    if pack(raw,s.get('captured_at'),s.get('source'))!=packet:raise ValueError('Source packet mismatch')
    return s
