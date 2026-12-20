"""One offline flow from saved Browse bytes and explicit human reviews to a report bundle."""
import argparse, json, os, copy, html, math
from pathlib import Path
from . import reviewed_auction_v130 as reviewed, auction_lot_link_v153 as links
from . import sold_evidence_v59 as sold, business_panel_v339 as panel
from .auction_watch_v119 import snapshot,timestamp
from .ebay_browse_v128 import parse
from .browse_transport_v251 import decode_response
from .workflow import digest,read_input
from .transfer import encoded,write_new

# V340: keep every parsed auction, preserve unknowns and disclose incomplete page.
def intake(raw,captured_at,now,source):
    if source not in ('synthetic_fixture','authorized_export','manual_review'):raise ValueError('Explicit source required')
    if not isinstance(raw,bytes) or not 0<len(raw)<=reviewed.MAX_RAW:raise ValueError('Raw response limit')
    if not 0<=(timestamp(now)-timestamp(captured_at)).total_seconds()<=120:raise ValueError('Stale/future source')
    parsed=parse(decode_response(raw))
    snap=dict(schema='jarvis-auction-snapshot-v119',captured_at=captured_at,source=source,rows=parsed['rows'])
    snapshot(snap)
    return snap,dict(raw_sha256=digest(raw),parsed_count=len(snap['rows']),skipped=parsed['skipped'],has_next=parsed['has_next'],source_authenticated=False)

# V341: a review may confirm the auction without confirming any model. OCR never creates a confirmed lot.
def prepare(raw,snap,entries,now):
    if not isinstance(entries,dict) or not set(entries)<= {r['id'] for r in snap['rows']}:raise ValueError('Unbound review entry')
    snap=copy.deepcopy(snap);bundles={};tasks=[]
    for i,r in enumerate(snap['rows']):
        entry=entries.get(r['id'])
        if r['id'] not in entries:
            tasks.append(dict(id=r['id'],title=r['title'],url=r['url'],state='review_listing',bid_cents=r['bid_cents'],shipping_cents=r['shipping_cents'],ends_at=r['ends_at']));continue
        if not isinstance(entry,dict) or set(entry)!={'review','lot','lot_confirmed','sales_csv','sales_reviewed'}:raise ValueError('Review entry schema')
        if type(entry['lot_confirmed']) is not bool or type(entry['sales_reviewed']) is not bool:raise ValueError('Explicit confirmation flags required')
        ev=reviewed.build(raw,snap['captured_at'],entry['review'],now)
        rr=ev['packet']['snapshot']['rows'][0]
        if rr['id']!=r['id']:raise ValueError('Review ID mismatch')
        snap['rows'][i]=rr
        lot=entry['lot'];csv=entry['sales_csv']
        if lot is None:
            if entry['lot_confirmed'] or csv is not None or entry['sales_reviewed']:raise ValueError('Model review required before sales')
            tasks.append(dict(id=r['id'],title=r['title'],url=r['url'],state='review_models'));continue
        link=links.bind(ev,lot,now,confirmed=entry['lot_confirmed'])
        # V342: import exact-variant sales only with explicit human review.
        if csv is None:
            if entry['sales_reviewed']:raise ValueError('No sales CSV to review')
            packets=[];tasks.append(dict(id=r['id'],title=r['title'],url=r['url'],state='research_sold_prices'))
        else:
            packets=[sold.prepare(lot,csv,timestamp(now).date().isoformat(),reviewed=entry['sales_reviewed'])]
        bundles[r['id']]=dict(link=link,evidence=ev,lot=copy.deepcopy(lot),packets=packets)
    snapshot(snap)
    return snap,bundles,tasks

# V343: coherent ranking and reviewable queue, without updating a delivery or monitoring ledger.
def run(raw,captured_at,now,source,entries,single_policy,collection_policy,costs,alarm_policy):
    snap,origin=intake(raw,captured_at,now,source)
    snap,bundles,tasks=prepare(raw,snap,entries,now)
    report=panel.build(snap,single_policy,collection_policy,bundles,now,costs,alarm_policy)
    existing={x['id'] for x in tasks}
    for k in ('single','collection'):
        for r in report[k]['review_queue']:
            if r['id'] not in existing:
                tasks.append(dict(id=r['id'],title=r['title'],url=r['url'],state=r['state']));existing.add(r['id'])
    queue=dict(schema='jarvis-offline-intents-v344',snapshot_sha256=report['snapshot_sha256'],policy_sha256=report['policy_sha256'],as_of=now,proposed=report['intents'],limit_per_cycle=alarm_policy['max_per_cycle'],deduplication_applied=False,notifications_sent=False,live_network=False)
    meta=dict(schema='jarvis-business-flow-v344',origin=origin,snapshot_sha256=report['snapshot_sha256'],bundles_sha256=report['bundles_sha256'],entries_sha256=digest(encoded(entries)),as_of=now,source=source,review_tasks=tasks,summary=panel.summary(report),live_network=False,notifications_sent=False,automatic_bid=False,purchase_approved=False)
    return dict(snapshot=snap,bundles=bundles,report=report,queue=queue,meta=meta,raw=raw)

# V344: new local directory only; marker written last. Partial output is never a completed run.
def export(result,out):
    out=Path(out)
    files={'snapshot.json':result['snapshot'],'bundles.json':result['bundles'],'panel.json':result['report'],'alarm_intents.json':result['queue'],'run.json':result['meta']}
    esc=lambda x:html.escape(str(x),quote=True)
    tasks=result['meta']['review_tasks'];origin=result['meta']['origin']
    review_html='<section id="review-tasks"><h2>Zadania do ręcznej weryfikacji ('+str(len(tasks))+')</h2><p>Strona źródłowa: '+str(origin['parsed_count'])+' aukcji, pominięto '+str(origin['skipped'])+'; następna strona: '+('tak' if origin['has_next'] else 'nie')+'.</p><ul>'+''.join('<li>'+esc(t['title'])+' | '+esc(t['state'])+' | '+esc(t['url'])+'</li>' for t in tasks)+'</ul></section>'
    rendered=panel.render(result['report']).replace('<footer>',review_html+'<footer>',1).encode('utf-8')
    if digest(result['raw'])!=origin['raw_sha256']:raise ValueError('Raw source mismatch')
    out.mkdir(mode=0o700,exist_ok=False)
    for name,obj in files.items():write_new(out/name,obj)
    with os.fdopen(os.open(out/'panel.html',os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600),'wb') as f:f.write(rendered)
    with os.fdopen(os.open(out/'source.json',os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600),'wb') as f:f.write(result['raw'])
    manifest={name:digest((out/name).read_bytes()) for name in sorted([*files,'panel.html','source.json'])}
    write_new(out/'complete.json',dict(schema='jarvis-flow-complete-v344',files=manifest))
    return manifest

def verify_output(out):
    out=Path(out)
    if out.is_symlink() or not out.is_dir():raise ValueError('Invalid output directory')
    mark=json.loads(read_input(out/'complete.json'))
    names={'snapshot.json','bundles.json','panel.json','alarm_intents.json','run.json','panel.html','source.json'}
    if set(mark)!={'schema','files'} or mark['schema']!='jarvis-flow-complete-v344' or set(mark['files'])!=names or {p.name for p in out.iterdir()}!=names|{'complete.json'}:raise ValueError('Incomplete output')
    if any(digest(read_input(out/k))!=v for k,v in mark['files'].items()):raise ValueError('Output hash mismatch')
    return mark

def load_local(path):
    raw=read_input(path)
    if not 0<len(raw)<=4*1024*1024:raise ValueError('Local JSON size limit')
    def pairs(xs):
        d={}
        for k,v in xs:
            if k in d:raise ValueError('Duplicate JSON key')
            d[k]=v
        return d
    def invalid(_):raise ValueError('Nonfinite JSON')
    data=json.loads(raw,object_pairs_hook=pairs,parse_constant=invalid)
    if not isinstance(data,dict):raise ValueError('Object required')
    stack=[(data,0)]
    while stack:
        value,depth=stack.pop()
        if depth>64:raise ValueError('JSON nesting limit')
        if isinstance(value,dict):stack.extend((v,depth+1) for v in value.values())
        elif isinstance(value,list):stack.extend((v,depth+1) for v in value)
        elif isinstance(value,float) and not math.isfinite(value):raise ValueError('Nonfinite JSON')
    return data

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='cmd',required=True)
    r=sub.add_parser('run')
    for key in ('raw','captured-at','now','source','reviews','single-policy','collection-policy','costs','alarm-policy','out'):r.add_argument('--'+key,required=True)
    v=sub.add_parser('verify');v.add_argument('--out',required=True)
    a=p.parse_args(argv)
    if a.cmd=='verify':verify_output(a.out);print('OK');return
    load=load_local
    result=run(read_input(a.raw),a.captured_at,a.now,a.source,load(a.reviews),load(a.single_policy),load(a.collection_policy),load(a.costs),load(a.alarm_policy))
    export(result,a.out);verify_output(a.out);print(a.out)
if __name__=='__main__':main()
