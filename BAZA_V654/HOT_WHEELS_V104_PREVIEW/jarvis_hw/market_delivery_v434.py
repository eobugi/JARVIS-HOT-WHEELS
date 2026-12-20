"""V430–434: requalify undelivered synthetic market alerts. No live transport.
Separate explicit queue, immutable payload revisions, fail closed on ambiguous delivery.
"""
import argparse
import json
import os
import sqlite3
from contextlib import contextmanager, closing
from decimal import Decimal
from pathlib import Path
from . import market_delivery_v394 as old, market_panel_v359 as panel, market_changes_v354 as market
from .auction_watch_v119 import timestamp, cents
from .delivery_queue_v125 import identity
from .opportunity_alert_v334 import LEVEL, SOUNDS, validate_policy
from .transfer import encoded, hash_ok
from .workflow import digest, read_input

SCHEMA='jarvis-market-delivery-simulation-v434'
META='CREATE TABLE meta (binding BLOB NOT NULL, changed TEXT NOT NULL)'
EVENTS='CREATE TABLE events (id TEXT PRIMARY KEY, payload BLOB NOT NULL, state TEXT NOT NULL, changed TEXT NOT NULL, provider TEXT, reason TEXT)'
STATES={'pending','superseded','cancelled','sending','accepted','failed','unknown'}
BLOCK={'sending','failed','unknown'}


def policy_context(sales,costs,single_policy,collection_policy,alarm_policy,max_total_cents):
    validate_policy(alarm_policy)
    if not cents(max_total_cents) or not max_total_cents:raise ValueError('Budget required')
    return dict(sales=str(Path(sales).resolve()),costs=costs,single_policy=single_policy,collection_policy=collection_policy,alarm_policy=alarm_policy,max_total_cents=max_total_cents)


# V430: bind to the journal and its exact V369 policy. Reserve a journal read window
# against concurrent V369 writers; no journal records are changed by this module.
@contextmanager
def current(journal,context,now):
    p=Path(journal);ident=identity(p);timestamp(now)
    if not isinstance(context,dict) or set(context)!={'sales','costs','single_policy','collection_policy','alarm_policy','max_total_cents'}:raise ValueError('Exact policy context required')
    if context!=policy_context(**context):raise ValueError('Noncanonical policy context')
    with closing(sqlite3.connect(p.resolve().as_uri()+'?mode=rw',uri=True,timeout=5,isolation_level=None)) as db:
        db.execute('BEGIN IMMEDIATE')
        if identity(p)!=ident:raise ValueError('Journal replaced')
        cap,report,h=old.head(p)
        k=digest(encoded([cap['scope'],cap['snapshot']['source'],context['costs'],context['single_policy'],context['collection_policy'],context['alarm_policy'],context['max_total_cents'],'simulation',context['sales']]))
        if db.execute('SELECT DISTINCT policy FROM cycles').fetchall()!=[(k,)]:raise ValueError('Policy binding mismatch')
        if not old.fresh(cap,report,now):raise ValueError('Stale/future market cycle; no delivery')
        fresh=old.intents(p,now)  # independently validates the newly committed proposals
        binding=dict(schema=SCHEMA,journal=str(p.resolve()),identity=list(ident),policy=k)
        yield binding,cap,report,h,fresh
        if identity(p)!=ident:raise ValueError('Journal replaced')
        db.rollback()


def lifecycle(row):
    return 'fixed' if row['format']=='fixed' else ('auction:'+timestamp(row['ends_at']).isoformat() if row['ends_at'] else 'auction:unknown')


def model_binding(row,rank):
    v=rank['valuation'];cov=v.get('coverage') or {}
    # Use stable identity, not estimate hash which changes with price and evidence.
    lot=cov.get('lot_sha256') or v.get('lot_sha256') or v.get('identity')
    if lot is None and isinstance(v.get('rows'),list) and v['rows']:
        identities=[(x['sku'],x['identity']) for x in v['rows']]
        if any(not isinstance(s,str) or not hash_ok(h) for s,h in identities):raise ValueError('Invalid collection identity')
        lot=digest(encoded([v['quantity'],sorted(identities)]))
    if not hash_ok(lot):raise ValueError('Stable valuation identity missing')
    return digest(encoded([row[k] for k in ('id','title','url','format','currency','declared_quantity')]+[lifecycle(row),lot]))


# V431: current price and conservative ranking determine eligibility and sound.
# A rank is still human-reviewed evidence, not proof of actual market availability.
def candidate(row,rank,report,h,now,context,cap):
    policy=context['alarm_policy'];budget=context['max_total_cents'] if row['format']=='fixed' else context['collection_policy' if rank and 'quantity' in rank['valuation'] else 'single_policy']['max_total_cents']
    if rank is None or row['status']=='ended':return None
    if rank['kind']!=row['format'] or rank['url']!=row['url'] or rank['title']!=row['title'] or rank['current_total_cents']!=market.total(row):raise ValueError('Ranking/capture mismatch')
    total=market.total(row);v=rank['valuation'];profit=Decimal(v['forecast']['profit_before_tax_eur']);ceiling=Decimal(v.get('maximum_price_eur',v.get('maximum_bid_eur')))
    if not profit.is_finite() or not ceiling.is_finite():raise ValueError('Nonfinite valuation')
    if total is None or total>budget or profit*100<policy['min_profit_cents'] or Decimal(row['bid_cents'])/100>ceiling:return None
    fixed=row['format']=='fixed';remaining=None
    if not fixed:
        if row['status']!='active' and row['id'] not in report.get('reviewed_active_auction_ids',[]):return None
        remaining=int((timestamp(row['ends_at'])-timestamp(now)).total_seconds())
        search=context['collection_policy' if 'quantity' in v else 'single_policy']
        if remaining<max(60,search['min_remaining_seconds']) or remaining>search['max_remaining_seconds'] or (timestamp(now)-timestamp(cap['snapshot']['captured_at'])).total_seconds()>search['max_snapshot_age_seconds']:return None
    elif row['ends_at'] is not None and timestamp(row['ends_at'])<=timestamp(now):return None
    category='interesting'
    if not rank['partial']:
        if remaining is not None and remaining<=policy['urgent_seconds']:category='urgent'
        elif profit*100>=policy['exceptional_profit_cents']:category='exceptional'
    quantity=v.get('quantity',1);priced=v.get('priced',1)
    if type(quantity) is not int or type(priced) is not int or not 1<=priced<=quantity or (not rank['partial'] and priced<quantity):raise ValueError('Invalid valuation coverage')
    model=model_binding(row,rank)
    title=' '.join(row['title'].split())[:220]
    msg=(f'SYMULACJA | {title}\nZakup z dostawą: {Decimal(total)/100:.2f} EUR\nZysk prognozowany przed podatkiem: {profit:.2f} EUR\nLimit ceny bez dostawy: {ceiling:.2f} EUR\nWycena: {priced}/{quantity} szt. | '+('Kup teraz' if fixed else 'Licytacja')+f'\n{row["url"]}\nWymaga ręcznej weryfikacji. Dane testowe.')
    if len(msg)>1024:raise ValueError('Message too long')
    item=dict(schema=SCHEMA,head=h,as_of=report['as_of'],listing_id=row['id'],kind_key=lifecycle(row),model_binding=model,category=category,sound=SOUNDS[category],priority='urgent' if category=='urgent' else 'normal',ends_at=row['ends_at'],message=msg,profit_eur=str(profit),current_total_cents=total,maximum_price_eur=str(ceiling),quantity=quantity,priced=priced,url=row['url'])
    item['event_id']=digest(encoded(item));return item


def key(i):return i['listing_id'],i['kind_key']


# V432: separate queue with auditable revisions. Cancellation is not a send attempt.
def initialize(path,journal,context,now):
    p=Path(path)
    if p.resolve()==Path(journal).resolve():raise ValueError('Separate queue required')
    with current(journal,context,now) as (binding,*_):
        fd=os.open(p,os.O_CREAT|os.O_EXCL|os.O_WRONLY|os.O_NOFOLLOW,0o600);os.close(fd)
        with closing(sqlite3.connect(p)) as db,db:
            db.execute('PRAGMA application_id=1246254434');db.execute(META);db.execute(EVENTS)
            db.execute('INSERT INTO meta VALUES (?,?)',(encoded(binding),now))


@contextmanager
def store(path,binding,now,expected_identity=None):
    p=Path(path);ident=identity(p)
    if expected_identity is not None and ident!=expected_identity:raise ValueError('Queue replaced')
    with closing(sqlite3.connect(p.resolve().as_uri()+'?mode=rw',uri=True,timeout=5,isolation_level=None)) as db:
        db.execute('PRAGMA trusted_schema=OFF');db.execute('BEGIN IMMEDIATE')
        if identity(p)!=ident:raise ValueError('Queue replaced')
        if db.execute('PRAGMA application_id').fetchone()[0]!=1246254434 or db.execute('SELECT type,name,sql FROM sqlite_master ORDER BY name').fetchall()!=[('table','events',EVENTS),('table','meta',META),('index','sqlite_autoindex_events_1',None)]:raise ValueError('Not a V434 simulation queue')
        m=db.execute('SELECT binding,changed FROM meta').fetchall()
        if len(m)!=1 or m[0][0]!=encoded(binding) or timestamp(now)<timestamp(m[0][1]):raise ValueError('Queue binding/time mismatch')
        rows=checked(db)
        if any(timestamp(r['changed'])>timestamp(m[0][1]) for r in rows):raise ValueError('Queue chronology mismatch')
        yield db,rows
        checked(db);db.execute('UPDATE meta SET changed=?',(now,))
        if identity(p)!=ident:raise ValueError('Queue replaced')
        db.commit()


def checked(db):
    rows=[];pending=set();providers=set()
    for eid,raw,state,changed,provider,reason in db.execute('SELECT * FROM events ORDER BY id'):
        i=json.loads(raw)
        if not isinstance(i,dict) or encoded(i)!=raw or i.get('schema')!=SCHEMA or i.get('event_id')!=eid or digest(encoded({k:v for k,v in i.items() if k!='event_id'}))!=eid:raise ValueError('Invalid payload revision')
        if state not in STATES or timestamp(changed)<timestamp(i['as_of']) or (state=='accepted')!=(isinstance(provider,str) and provider.startswith('SIM')) or (provider is not None and state!='accepted') or (reason is not None and not isinstance(reason,str)):raise ValueError('Invalid queue state')
        if provider is not None:
            if provider in providers:raise ValueError('Duplicate provider ID')
            providers.add(provider)
        if state=='pending':
            if key(i) in pending:raise ValueError('Duplicate pending lifecycle')
            pending.add(key(i))
        rows.append(dict(id=eid,intent=i,state=state,changed=changed,provider=provider,reason=reason))
    return rows


def blocked(i,history):
    for r in history:
        x=r['intent']
        if key(x)!=key(i):continue
        if x['model_binding']!=i['model_binding']:return True
        if r['state'] in BLOCK:return True
        if r['state']=='accepted':
            if LEVEL[x['category']]>=LEVEL[i['category']] and (i['kind_key']!='fixed' or x['current_total_cents']<=i['current_total_cents']):return True
    return False


def plan(cap,report,h,fresh,rows,now,context):
    byid={r['id']:r for r in cap['snapshot']['rows']};ranks={r['id']:r for r in panel.ranking(report)}
    proposed={(i['listing_id'],lifecycle(byid[i['listing_id']])) for i in fresh}
    pending={key(r['intent']):r for r in rows if r['state']=='pending'}
    chosen={};reasons={}
    for k in sorted(proposed|set(pending)):
        row=byid.get(k[0]);i=None
        if row is not None and lifecycle(row)==k[1]:
            i=candidate(row,ranks.get(k[0]),report,h,now,context,cap)
        if i is None:reasons[k]='not_currently_eligible';continue
        if k in pending and i['model_binding']!=pending[k]['intent']['model_binding']:
            reasons[k]='identity_changed';continue  # new manual review, not continuation
        if blocked(i,rows):reasons[k]='delivery_history_blocks';continue
        if any(r['id']==i['event_id'] and r['state']!='pending' for r in rows):reasons[k]='revision_already_closed';continue
        chosen[k]=i
    return chosen,reasons


def apply(db,rows,chosen,reasons,now):
    result=dict(added=0,updated=0,kept=0,cancelled=0)
    pending={key(r['intent']):r for r in rows if r['state']=='pending'}
    for k,r in pending.items():
        i=chosen.get(k)
        if i is not None and i['event_id']==r['id']:
            result['kept']+=1;continue
        state='superseded' if i is not None else 'cancelled'
        db.execute('UPDATE events SET state=?,changed=?,reason=? WHERE id=?',(state,now,'fresh_revision' if i else reasons.get(k,'not_currently_eligible'),r['id']))
        if i is None:result['cancelled']+=1
    for k,i in chosen.items():
        if k in pending and pending[k]['id']==i['event_id']:continue
        db.execute('INSERT INTO events VALUES (?,?,?,?,NULL,NULL)',(i['event_id'],encoded(i),'pending',now))
        result['updated' if k in pending else 'added']+=1
    return result


def reconcile(path,journal,context,now):
    if Path(path).resolve()==Path(journal).resolve():raise ValueError('Separate queue required')
    with current(journal,context,now) as (binding,cap,report,h,fresh):
        with store(path,binding,now) as (db,rows):
            chosen,reasons=plan(cap,report,h,fresh,rows,now,context)
            return dict(apply(db,rows,chosen,reasons,now),notifications_sent=False,live_network=False)


# V433: claim durably, check clock and latest eligibility again, simulate only.
# A crash between claim and result leaves sending, which blocks automatic retries.
def dispatch(path,journal,context,now,*,clock=None):
    if Path(path).resolve()==Path(journal).resolve():raise ValueError('Separate queue required')
    ident=identity(path);results=[];at=now
    limit=validate_policy(context['alarm_policy'])['max_per_cycle']
    for _ in range(limit):
        next_at=clock() if clock else at
        if timestamp(next_at)<timestamp(at):raise ValueError('Clock moved backward')
        at=next_at
        with current(journal,context,at) as (binding,cap,report,h,fresh):
            with store(path,binding,at,ident) as (db,rows):
                chosen,reasons=plan(cap,report,h,fresh,rows,at,context);apply(db,rows,chosen,reasons,at)
                active=checked(db)
                used=sum(r['intent']['head']==h and r['state'] in {'sending','accepted','failed','unknown'} for r in active)
                pending=sorted((r for r in active if r['state']=='pending'),key=lambda r:(-LEVEL[r['intent']['category']],-Decimal(r['intent']['profit_eur']),r['id']))
                if used>=context['alarm_policy']['max_per_cycle'] or not pending:break
                e=pending[0];i=e['intent'];claim_at=at;db.execute("UPDATE events SET state='sending',changed=? WHERE id=?",(at,e['id']))
            # Journal is still locked. A changed clock can make the reservation stale.
            next_at=clock() if clock else at
            if timestamp(next_at)<timestamp(at):raise ValueError('Clock moved backward after claim')
            at=next_at;state='pending';reason='stale_before_transport';provider=None;replacement=None
            if identity(path)!=ident or list(identity(journal))!=binding['identity']:raise ValueError('Store replaced after claim; do not retry')
            with store(path,binding,at,ident) as (_,rows):
                if next((r for r in rows if r['id']==e['id']),None)!=dict(e,state='sending',changed=claim_at):raise ValueError('Claim changed before transport; do not retry')
            if old.fresh(cap,report,at):
                row=next(r for r in cap['snapshot']['rows'] if r['id']==i['listing_id']);rank=next(r for r in panel.ranking(report) if r['id']==i['listing_id'])
                again=candidate(row,rank,report,h,at,context,cap)
                if again is None:state='cancelled';reason='no_longer_eligible'
                elif again!=i:state='superseded';reason='changed_before_transport';replacement=again
                else:
                    remaining=int((timestamp(i['ends_at'])-timestamp(at)).total_seconds()) if i['ends_at'] else None
                    try:
                        reply=old.simulate_transport(i,remaining);state=reply['state'] if reply['state'] in {'accepted','failed','unknown'} else 'unknown';reason='simulation_only'
                        if state=='accepted':provider='SIM'+reply['provider_id']
                    except Exception:state='unknown';reason='ambiguous_simulation'
            with store(path,binding,at,ident) as (db,rows):
                actual=next((r for r in rows if r['id']==e['id']),None)
                if actual!=dict(e,state='sending',changed=claim_at):raise ValueError('Claim changed; do not retry')
                db.execute('UPDATE events SET state=?,changed=?,provider=?,reason=? WHERE id=?',(state,at,provider,reason,e['id']))
                if replacement is not None and not any(r['id']==replacement['event_id'] for r in rows):
                    db.execute('INSERT INTO events VALUES (?,?,?,?,NULL,NULL)',(replacement['event_id'],encoded(replacement),'pending',at))
            results.append(dict(event_id=e['id'],state='simulated_'+state))
            if state=='pending':break
    return dict(schema=SCHEMA,results=results,notifications_sent=False,live_network=False,physical_delivery_verified=False)


# V434: explicit local commands, separate from the V394 queue.
def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='cmd',required=True)
    for cmd in ('init','reconcile','dispatch'):
        a=sub.add_parser(cmd)
        for k in ('queue','journal','context','now'):a.add_argument('--'+k,required=True)
    a=p.parse_args(argv);context=json.loads(read_input(a.context))
    result={'init':initialize,'reconcile':reconcile,'dispatch':dispatch}[a.cmd](a.queue,a.journal,context,a.now)
    print(json.dumps(result if result is not None else dict(initialized=True,notifications_sent=False)))
if __name__=='__main__':main()
