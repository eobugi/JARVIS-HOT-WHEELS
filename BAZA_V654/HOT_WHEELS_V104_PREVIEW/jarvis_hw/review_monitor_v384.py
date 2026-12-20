"""Local reviewed identity registry and V369 integration; never sends or fetches.
Reusing identity saves typing, not the current human confirmation of listing contents.
"""
import argparse, json, os, sqlite3
from contextlib import closing, contextmanager
from pathlib import Path
from . import review_desk_v379 as desk, market_monitor_v369 as monitor, market_changes_v354 as market, auction_lot_link_v153 as link
from .sold_evidence_v59 import validate_lot
from .auction_watch_v119 import timestamp
from .workflow import digest
from .transfer import encoded
from .business_flow_v344 import load_local
from .collection_operator_v169 import write_html

SCHEMA='jarvis-review-registry-v384'

def initialize(path):
    fd=os.open(path,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600);os.close(fd)
    with closing(sqlite3.connect(path)) as db,db:
        db.execute('CREATE TABLE meta (schema TEXT NOT NULL)');db.execute('INSERT INTO meta VALUES (?)',(SCHEMA,))
        db.execute('CREATE TABLE identity (id TEXT NOT NULL, revision INTEGER NOT NULL, payload BLOB NOT NULL, sha TEXT NOT NULL, PRIMARY KEY(id,revision))')

@contextmanager
def connect(path,write=False):
    p=Path(path)
    if not p.is_file() or p.is_symlink():raise ValueError('Existing identity registry required')
    with closing(sqlite3.connect(p.resolve().as_uri()+('?mode=rw' if write else '?mode=ro'),uri=True)) as db,db:
        if db.execute('SELECT schema FROM meta').fetchall()!=[(SCHEMA,)]:raise ValueError('Registry schema mismatch')
        if write:db.execute('BEGIN IMMEDIATE')
        yield db

def current_row(c,id,now):
    at=market.check_capture(c);t=timestamp(now)
    if not 0<=(t-at).total_seconds()<=120:raise ValueError('Fresh capture required')
    rows=[r for r in c['snapshot']['rows'] if r['id']==id]
    if len(rows)!=1:raise ValueError('Listing not present')
    r=rows[0]
    if r['format'] not in ('fixed','auction') or r['status']=='ended' or market.total(r) is None or (r['ends_at'] is not None and timestamp(r['ends_at'])<=t):raise ValueError('Listing unavailable or cost unknown')
    return r

def identity_key(c,r):
    return dict(id=r['id'],title=r['title'],url=r['url'],format=r['format'],quantity=r['declared_quantity'],ends_at=timestamp(r['ends_at']).isoformat() if r['ends_at'] else None,scope=c['scope'],source=c['snapshot']['source'])

def head(db,id):
    rows=db.execute('SELECT revision,payload,sha FROM identity WHERE id=? ORDER BY revision',(id,)).fetchall()
    prev=None
    for n,(rev,b,h) in enumerate(rows,1):
        if rev!=n or digest(b)!=h:raise ValueError('Registry integrity mismatch')
        p=json.loads(b)
        if p['revision']!=rev or p['key']['id']!=id or p['previous_sha256']!=(prev['sha256'] if prev else None) or encoded(p)!=b:raise ValueError('Registry chain mismatch')
        validate_lot(p['lot']);prev=dict(record=p,sha256=h)
    return prev

# V380/381: store immutable manually reviewed identity, with exact listing binding.
def register(path,c,id,d,decision,now,*,listing_confirmed=False,expected_previous=None):
    if listing_confirmed is not True:raise ValueError('Confirm lot corresponds to listing')
    r=current_row(c,id,now);lot=desk.apply(d,decision)
    if not validate_lot(lot):raise ValueError('No verified identities')
    if r['declared_quantity'] is not None and r['declared_quantity']!=lot['declared_quantity']:raise ValueError('Quantity mismatch')
    with connect(path,True) as db:
        old=head(db,id)
        if expected_previous!=(old['sha256'] if old else None):raise ValueError('Explicit current revision required')
        if old and timestamp(now)<timestamp(old['record']['reviewed_at']):raise ValueError('Review time moved backward')
        p=dict(revision=old['record']['revision']+1 if old else 1,previous_sha256=expected_previous,key=identity_key(c,r),lot=lot,reviewed_at=now,capture_sha256=digest(encoded(c)),operator_confirmed=True)
        b=encoded(p);h=digest(b);db.execute('INSERT INTO identity VALUES (?,?,?,?)',(id,p['revision'],b,h));return dict(record=p,sha256=h)

def lookup(path,id):
    with connect(path) as db:return head(db,id)

# V382: prepare reusable identities, but require a new confirmation for each fresh capture.
def confirmation_template(path,c,id,now):
    r=current_row(c,id,now);h=lookup(path,id)
    if not h or h['record']['key']!=identity_key(c,r) or timestamp(now)<timestamp(h['record']['reviewed_at']):raise ValueError('Identity missing or listing changed; review again')
    return dict(listing_id=id,identity_sha256=h['sha256'],capture_sha256=digest(encoded(c)),confirmed_same_contents=False,confirmed_active=False,confirmed_shipping=False)

def resolve(path,c,confirmations,now,*,auction_evidence=None):
    market.check_capture(c);auction_evidence={} if auction_evidence is None else auction_evidence
    if not isinstance(confirmations,dict) or not isinstance(auction_evidence,dict) or not set(auction_evidence)<=set(confirmations):raise ValueError('Invalid confirmation set')
    reviews={};bundles={}
    for id,confirmation in confirmations.items():
        r=current_row(c,id,now);template=confirmation_template(path,c,id,now)
        for k in ('confirmed_same_contents','confirmed_active','confirmed_shipping'):template[k]=True
        if not isinstance(confirmation,dict) or confirmation!=template or any(confirmation[k] is not True for k in ('confirmed_same_contents','confirmed_active','confirmed_shipping')):raise ValueError('New explicit confirmation required')
        h=lookup(path,id)
        if not h or h['sha256']!=confirmation['identity_sha256']:raise ValueError('Registry changed')
        lot=h['record']['lot']
        if r['format']=='fixed':
            if id in auction_evidence:raise ValueError('Unexpected auction evidence')
            reviews[id]=dict(capture_sha256=template['capture_sha256'],listing_id=id,confirmed_active=True,lot_confirmed=True,lot=lot,packets=[])
        else:
            if id not in auction_evidence:raise ValueError('Fresh auction evidence required')
            ev=auction_evidence[id];l=link.bind(ev,lot,now,confirmed=True);rev=ev['review']
            if timestamp(ev['captured_at'])!=timestamp(c['snapshot']['captured_at']) or any(r[k]!=v for k,v in dict(id=rev['listing_id'],title=rev['title'],bid_cents=rev['bid_cents'],shipping_cents=rev['shipping_cents']).items()) or timestamp(r['ends_at'])!=timestamp(rev['ends_at']):raise ValueError('Auction capture mismatch')
            bundles[id]=dict(link=l,evidence=ev,lot=lot,packets=[])
    return reviews,bundles

# V383/384: route both formats into the existing price vault and V369 journal.
def cycle(registry,journal,sales,c,confirmations,now,costs,single_policy,collection_policy,alarm_policy,max_total_cents,*,mode,auction_evidence=None):
    if len({Path(p).resolve() for p in (registry,journal,sales)})!=3:raise ValueError('Separate stores required')
    reviews,bundles=resolve(registry,c,confirmations,now,auction_evidence=auction_evidence)
    return monitor.cycle(journal,sales,c,reviews,bundles,now,costs,single_policy,collection_policy,alarm_policy,max_total_cents,mode=mode)

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='cmd',required=True)
    for cmd in ('init','register','template','cycle'):
        a=sub.add_parser(cmd);a.add_argument('--registry',required=True)
        if cmd!='init':a.add_argument('--capture',required=True);a.add_argument('--now',required=True)
        if cmd in ('register','template'):a.add_argument('--id',required=True)
        if cmd=='register':
            for k in ('desk','decisions'):a.add_argument('--'+k,required=True)
            a.add_argument('--confirm-listing',action='store_true');a.add_argument('--expected-previous')
        if cmd=='cycle':
            for k in ('journal','vault','confirmations','costs','single-policy','collection-policy','alarm-policy','html'):a.add_argument('--'+k,required=True)
            a.add_argument('--revaluation',action='store_true');a.add_argument('--auction-evidence');a.add_argument('--mode',choices=['simulation','reviewed'],required=True);a.add_argument('--max-total-cents',type=int,required=True)
    a=p.parse_args(argv)
    if a.cmd=='init':initialize(a.registry);return
    c=load_local(a.capture)
    if a.cmd=='register':print(json.dumps(register(a.registry,c,a.id,load_local(a.desk),load_local(a.decisions),a.now,listing_confirmed=a.confirm_listing,expected_previous=a.expected_previous)['sha256']))
    elif a.cmd=='template':print(json.dumps(confirmation_template(a.registry,c,a.id,a.now)))
    else:
        if os.path.lexists(a.html):raise FileExistsError(a.html)
        runner=cycle
        if a.revaluation:
            from .revaluation_v389 import cycle as runner
        r=runner(a.registry,a.journal,a.vault,c,load_local(a.confirmations),a.now,load_local(a.costs),load_local(a.single_policy),load_local(a.collection_policy),load_local(a.alarm_policy),a.max_total_cents,mode=a.mode,auction_evidence=load_local(a.auction_evidence) if a.auction_evidence else None)
        write_html(a.html,monitor.render(r))
if __name__=='__main__':main()
