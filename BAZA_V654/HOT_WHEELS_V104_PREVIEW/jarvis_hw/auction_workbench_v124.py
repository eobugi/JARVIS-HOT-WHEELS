"""Offline CLI for import, journal ingest, audit and read-only HTML output."""
import argparse,json,os
from pathlib import Path
from .auction_source_v120 import pack,MAX_BYTES,SOURCES
from .auction_state_v122 import ingest,audit
from .auction_panel_v123 import render
from .transfer import encoded,write_new

def read_limited(path,limit):
    with open(path,'rb') as f:raw=f.read(limit+1)
    if len(raw)>limit:raise ValueError('Input size limit')
    return raw

def load(path):
    def pairs(xs):
        d={}
        for k,v in xs:
            if k in d:raise ValueError('Duplicate JSON key')
            d[k]=v
        return d
    def invalid(_):raise ValueError('Non-finite JSON value')
    return json.loads(read_limited(path,32*1024*1024),object_pairs_hook=pairs,parse_constant=invalid)

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='cmd',required=True)
    a=sub.add_parser('import-csv');a.add_argument('--csv',required=True);a.add_argument('--captured-at',required=True);a.add_argument('--source',choices=SOURCES,required=True);a.add_argument('--out',required=True)
    a=sub.add_parser('ingest');a.add_argument('--packet',required=True);a.add_argument('--profile',required=True);a.add_argument('--as-of',required=True);a.add_argument('--db',required=True)
    a=sub.add_parser('audit');a.add_argument('--db',required=True);a.add_argument('--expected-head')
    a=sub.add_parser('panel');a.add_argument('--db',required=True);a.add_argument('--out',required=True)
    a=p.parse_args(argv)
    if a.cmd=='import-csv':write_new(a.out,pack(read_limited(a.csv,MAX_BYTES),a.captured_at,a.source))
    elif a.cmd=='ingest':print(encoded(ingest(a.db,load(a.packet),load(a.profile),a.as_of)).decode())
    elif a.cmd=='audit':
        r=audit(a.db,expected_head=a.expected_head);print(encoded(dict(runs=len(r['runs']),intents=len(r['intents']),head_sha256=r['head_sha256'],source=r['source'],external_authentication=False,notifications_sent=False)).decode())
    else:
        data=render(a.db).encode('utf-8')
        with os.fdopen(os.open(a.out,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600),'wb') as f:f.write(data)
if __name__=='__main__':main()
