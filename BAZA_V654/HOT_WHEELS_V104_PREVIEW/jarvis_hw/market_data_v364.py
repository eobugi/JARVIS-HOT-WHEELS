"""Reviewed sold-data vault and read-only Browse request preparation, no network."""
import argparse, copy, csv, html, io, json, os, re, sqlite3
from contextlib import closing, contextmanager
from pathlib import Path
from urllib.parse import urlencode
from . import sold_evidence_v59 as sold, fresh_valuation_v319 as fresh, market_panel_v359 as panel, market_changes_v354 as market
from .auction_watch_v119 import timestamp
from .ebay_browse_v128 import URL
from .ebay_gate_v220 import query_text
from .transfer import encoded, write_new
from .workflow import digest
from .business_flow_v344 import load_local

# V360: explicit separate vaults for synthetic tests and human-reviewed evidence.
def initialize(path, *, mode):
    if mode not in ('reviewed','simulation'):raise ValueError('Explicit evidence mode required')
    fd=os.open(path,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600);os.close(fd)
    with closing(sqlite3.connect(path)) as db,db:
        db.execute('CREATE TABLE meta (mode TEXT NOT NULL)');db.execute('INSERT INTO meta VALUES (?)',(mode,))
        db.execute('CREATE TABLE evidence (listing_id TEXT PRIMARY KEY, fingerprint TEXT NOT NULL, payload BLOB NOT NULL)')

@contextmanager
def connect(path,mode,write=False):
    p=Path(path)
    if mode not in ('reviewed','simulation') or not p.is_file() or p.is_symlink():raise ValueError('Existing evidence vault required')
    with closing(sqlite3.connect(p.resolve().as_uri()+('?mode=rw' if write else '?mode=ro'),uri=True)) as db,db:
        if db.execute('SELECT mode FROM meta').fetchall()!=[(mode,)]:raise ValueError('Evidence mode mismatch')
        if write:db.execute('BEGIN IMMEDIATE')
        yield db

def fingerprint(row):
    return digest(encoded([row[k] for k in ('identity','sold_date','title','evidence')]+[str(sold.money(row[k])) for k in ('item_eur','shipping_eur')]))

def ingest(path,lot,text,as_of,*,mode,reviewed=False):
    packet=sold.prepare(lot,text,as_of,reviewed=reviewed);added=duplicate=0
    with connect(path,mode,True) as db:
        for r in packet['rows']:
            key=r['listing_id'];fp=fingerprint(r);prior=db.execute('SELECT fingerprint FROM evidence WHERE listing_id=?',(key,)).fetchone()
            if prior:
                if prior[0]!=fp:raise ValueError('Conflicting evidence for listing '+key)
                duplicate+=1;continue
            payload=dict(lot=lot,packet=packet,listing_id=key)
            db.execute('INSERT INTO evidence VALUES (?,?,?)',(key,fp,encoded(payload)));added+=1
    return dict(added=added,duplicates=duplicate,mode=mode,source_verified=False)

# V361/362: revalidate original reviewed evidence, map by exact identity, filter at analysis date.
def packets_for(path,lot,as_of,*,mode,purchase_id=None):
    end=sold.iso(as_of);cars=sold.validate_lot(lot);identities={}
    for c in cars:identities.setdefault(sold.identity(c),c.sku)
    rows=[];skipped=0;historical=0
    with connect(path,mode) as db:
        for key,fp,raw in db.execute('SELECT listing_id,fingerprint,payload FROM evidence ORDER BY listing_id'):
            p=json.loads(raw);matches=[r for r in sold.verify(p['lot'],p['packet']) if r['listing_id']==key]
            if p['listing_id']!=key or len(matches)!=1 or fingerprint(matches[0])!=fp:raise ValueError('Evidence integrity mismatch')
            r=matches[0]
            if r['identity'] not in identities or key==purchase_id:continue
            if sold.iso(p['packet']['as_of'])>end or sold.iso(r['sold_date'])>end:skipped+=1;continue
            if fresh.age_band(r['sold_date'],as_of) not in ('recent_7','supplement_8_30'):historical+=1;continue
            x={k:r[k] for k in sold.HEADER};x['sku']=identities[r['identity']];rows.append(x)
    if len(rows)>1000:raise ValueError('Too many matching sales; manual selection required')
    packets=[]
    if rows:
        f=io.StringIO();w=csv.DictWriter(f,fieldnames=sold.HEADER,delimiter=';');w.writeheader();w.writerows(rows)
        packets=[sold.prepare(lot,f.getvalue(),as_of,reviewed=True)]
    return packets,dict(matching_current=len(rows),historical_excluded=historical,future_evidence_excluded=skipped,source_verified=False,mode=mode)

# V363: prepare only. No token, transport, or live approval bypass.
def browse_plan(query,category,*,limit=20,offset=0,sort='newlyListed'):
    query_text(query)
    if any(0xD800<=ord(c)<=0xDFFF for c in query) or not isinstance(category,str) or not re.fullmatch('[0-9]{1,12}',category):raise ValueError('Explicit eBay leaf category required')
    if type(limit) is not int or not 1<=limit<=200 or type(offset) is not int or not 0<=offset<10000 or offset+limit>10000 or offset%limit or sort not in ('newlyListed','endingSoonest'):raise ValueError('Invalid page parameters')
    params=dict(q=query,category_ids=category,filter='buyingOptions:{AUCTION|FIXED_PRICE},deliveryCountry:DE',limit=limit,offset=offset,sort=sort)
    return dict(query=query,category=category,limit=limit,offset=offset,sort=sort,method='GET',url=URL+'?'+urlencode(params),headers={'X-EBAY-C-MARKETPLACE-ID':'EBAY_DE','Accept':'application/json'},scope='DE:'+digest(encoded(params)),network_used=False,authorization_required=True,leaf_category_requires_confirmation=True)

def capture_response(raw,captured_at,now,plan,*,source):
    if source not in ('synthetic_fixture','authorized_export','manual_review'):raise ValueError('Explicit source required')
    if not isinstance(plan,dict):raise ValueError('Read plan required')
    try:expected=browse_plan(plan['query'],plan['category'],limit=plan['limit'],offset=plan['offset'],sort=plan['sort'])
    except (KeyError,TypeError) as e:raise ValueError('Read plan required') from e
    if plan!=expected:raise ValueError('Changed read plan')
    return market.intake(raw,captured_at,now,source,plan['scope'])

# V364: attach evidence to already reviewed listings only; ranking engine unchanged.
def build(path,current,previous,reviews,bundles,now,costs,single_policy,collection_policy,alarm_policy,max_total_cents,*,mode):
    market.check_capture(current)
    if (current['snapshot']['source']=='synthetic_fixture') != (mode=='simulation'):raise ValueError('Capture and evidence mode mismatch')
    with connect(path,mode):pass
    reviews=copy.deepcopy(reviews);bundles=copy.deepcopy(bundles);stats={};day=timestamp(now).date().isoformat()
    for group in (reviews,bundles):
        for key,entry in group.items():
            if key in stats or entry.get('packets'):raise ValueError('Use vault or direct packets, not both')
            entry['packets'],stats[key]=packets_for(path,entry['lot'],day,mode=mode,purchase_id=key)
    report=panel.build(current,previous,reviews,bundles,now,costs,single_policy,collection_policy,alarm_policy,max_total_cents)
    report['sold_vault']=stats;report['sold_vault_mode']=mode
    return report

def render(report):
    out=panel.render(report);esc=lambda x:html.escape(str(x),quote=True)
    rows=''.join('<li>'+esc(k)+' | aktualne: '+esc(v['matching_current'])+' | starsze wykluczone: '+esc(v['historical_excluded'])+'</li>' for k,v in sorted(report['sold_vault'].items()))
    return out.replace('</header>','</header><section><h2>V364 | Baza cen sprzedanych modeli</h2><p>Tryb: '+esc(report['sold_vault_mode'])+'. Źródła wymagają ręcznej weryfikacji.</p><ul>'+rows+'</ul></section>',1)

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='cmd',required=True)
    for cmd in ('init','import','coverage'):
        a=sub.add_parser(cmd);a.add_argument('--vault',required=True);a.add_argument('--mode',choices=['reviewed','simulation'],required=True)
        if cmd!='init':a.add_argument('--lot',required=True);a.add_argument('--as-of',required=True)
        if cmd=='import':a.add_argument('--csv',required=True);a.add_argument('--reviewed',action='store_true')
        if cmd=='coverage':a.add_argument('--out',required=True)
    a=sub.add_parser('plan');a.add_argument('--query',required=True);a.add_argument('--category',required=True);a.add_argument('--limit',type=int,default=20);a.add_argument('--offset',type=int,default=0);a.add_argument('--sort',default='newlyListed');a.add_argument('--out',required=True)
    a=sub.add_parser('capture');a.add_argument('--raw',required=True);a.add_argument('--captured-at',required=True);a.add_argument('--now',required=True);a.add_argument('--plan',required=True);a.add_argument('--source',required=True);a.add_argument('--out',required=True)
    a=sub.add_parser('panel');a.add_argument('--vault',required=True);a.add_argument('--mode',choices=['reviewed','simulation'],required=True);a.add_argument('--previous');a.add_argument('--max-total-cents',required=True,type=int);a.add_argument('--html',required=True)
    for k in ('current','reviews','bundles','now','costs','single-policy','collection-policy','alarm-policy'):a.add_argument('--'+k,required=True)
    a=p.parse_args(argv)
    if a.cmd=='init':initialize(a.vault,mode=a.mode)
    elif a.cmd=='import':print(json.dumps(ingest(a.vault,load_local(a.lot),Path(a.csv).read_text(encoding='utf-8-sig'),a.as_of,mode=a.mode,reviewed=a.reviewed)))
    elif a.cmd=='plan':write_new(a.out,browse_plan(a.query,a.category,limit=a.limit,offset=a.offset,sort=a.sort))
    elif a.cmd=='capture':
        from .workflow import read_input
        write_new(a.out,capture_response(read_input(a.raw),a.captured_at,a.now,load_local(a.plan),source=a.source))
    elif a.cmd=='panel':
        from .collection_operator_v169 import write_html
        report=build(a.vault,load_local(a.current),load_local(a.previous) if a.previous else None,load_local(a.reviews),load_local(a.bundles),a.now,load_local(a.costs),load_local(a.single_policy),load_local(a.collection_policy),load_local(a.alarm_policy),a.max_total_cents,mode=a.mode)
        write_html(a.html,render(report))
    else:
        lot=load_local(a.lot);packets,stats=packets_for(a.vault,lot,a.as_of,mode=a.mode);write_new(a.out,dict(coverage=fresh.coverage(lot,packets,a.as_of),vault=stats))
if __name__=='__main__':main()
