"""Offline opportunity monitoring. Generates reviewable intents, never delivers or fetches."""
import argparse,json,os,sqlite3
from contextlib import closing
from pathlib import Path
from decimal import Decimal
from . import opportunity_search_v324 as single, collection_search_v329 as collection
from .auction_watch_v119 import snapshot,timestamp,cents
from .transfer import encoded,write_new
from .workflow import digest,read_input
from .read_schedule_v138 import run as schedule_run

SOUNDS={'interesting':'incoming','exceptional':'cashregister','urgent':'magic'}
LEVEL={'interesting':1,'exceptional':2,'urgent':3}

# V330: explicit alarm policy, no guessed profit threshold.
def validate_policy(p):
    if not isinstance(p,dict) or set(p)!={'min_profit_cents','exceptional_profit_cents','urgent_seconds','max_per_cycle'}:raise ValueError('Explicit alarm policy required')
    if not all(cents(p[k]) for k in ('min_profit_cents','exceptional_profit_cents')) or not 0<p['min_profit_cents']<p['exceptional_profit_cents']:raise ValueError('Invalid profit thresholds')
    if type(p['urgent_seconds']) is not int or not 60<=p['urgent_seconds']<=3600 or type(p['max_per_cycle']) is not int or not 1<=p['max_per_cycle']<=20:raise ValueError('Invalid limits')
    return p

# V331: recompute both searches from inputs; partial valuations only get interesting alerts.
def plan(current,single_policy,collection_policy,bundles,now,costs,alarm_policy):
    p=validate_policy(alarm_policy);snapshot(current);t=timestamp(now)
    s=single.search(current,single_policy,bundles,now,costs)
    c=collection.search(current,collection_policy,bundles,now,costs)
    rows={r['id']:r for r in current['rows']}; intents={}
    for kind,group in [('single',s['ranked']),('collection',c['ranked_full']),('partial_collection',c['ranked_partial'])]:
        for d in group:
            r=rows[d['id']];v=d['valuation'];profit=Decimal(v['forecast']['profit_before_tax_eur']);remaining=int((timestamp(r['ends_at'])-t).total_seconds())
            if r['status']!='active' or remaining<60 or profit*100<p['min_profit_cents']:continue
            category='interesting'
            if kind!='partial_collection':
                if remaining<=p['urgent_seconds']:category='urgent'
                elif profit*100>=p['exceptional_profit_cents']:category='exceptional'
            quantity=v.get('quantity',1);priced=v.get('priced',1)
            title=' '.join(r['title'].split())[:220]
            msg=f"{title}\nZakup z dostawą: {Decimal(d['current_total_cents'])/100:.2f} EUR\nZysk modelowany przed podatkiem: {profit:.2f} EUR\nLimit ceny aukcji: {v['maximum_bid_eur']} EUR\nWycena: {priced}/{quantity} szt. | Do końca: {remaining} s\n{r['url']}\nWymaga ręcznej weryfikacji."
            item=dict(listing_id=r['id'],kind=kind,category=category,sound=SOUNDS[category],priority='urgent' if category=='urgent' else 'normal',ends_at=r['ends_at'],as_of=now,remaining_seconds=remaining,profit_eur=str(profit),current_total_cents=d['current_total_cents'],maximum_bid_eur=v['maximum_bid_eur'],priced=priced,quantity=quantity,url=r['url'],message=msg,estimate_sha256=v['estimate_sha256'],delivery_status='not_sent')
            item['event_id']=digest(encoded([r['id'],timestamp(r['ends_at']).isoformat(),category]))
            if r['id'] in intents:raise ValueError('Ambiguous single/collection classification')
            intents[r['id']]=item
    ranked=sorted(intents.values(),key=lambda x:(-LEVEL[x['category']],-Decimal(x['profit_eur']),x['remaining_seconds'],x['listing_id']))
    return dict(schema='jarvis-opportunity-alert-v334',as_of=now,snapshot_sha256=digest(encoded(current)),policy_sha256=digest(encoded([single_policy,collection_policy,alarm_policy,costs])),single=s,collection=c,intents=ranked,notifications_sent=False,live_network=False,automatic_bid=False,source_verified=False)

# V332: persistent simulation journal, one alert per listing/end/tier, only escalation.
# Explicit initialization. Losing this database invalidates deduplication; never recreate automatically.
def initialize(path):
    path=Path(path);fd=os.open(path,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600);os.close(fd)
    with closing(sqlite3.connect(path)) as db,db:
        db.execute('CREATE TABLE cycles (at TEXT PRIMARY KEY, policy TEXT NOT NULL, report BLOB NOT NULL)')
        db.execute('CREATE TABLE events (id TEXT PRIMARY KEY, listing TEXT NOT NULL, end_at TEXT NOT NULL, level INTEGER NOT NULL, cycle TEXT NOT NULL REFERENCES cycles(at))')

def cycle(path,current,single_policy,collection_policy,bundles,now,costs,alarm_policy):
    result=plan(current,single_policy,collection_policy,bundles,now,costs,alarm_policy);path=Path(path)
    if not path.is_file() or path.is_symlink():raise ValueError('Existing simulation journal required')
    at=timestamp(now).isoformat();selected=[];suppressed=[];deferred=[]
    with closing(sqlite3.connect(path.resolve().as_uri()+'?mode=rw',uri=True)) as db,db:
        db.execute('PRAGMA foreign_keys=ON');db.execute('BEGIN IMMEDIATE')
        previous=db.execute('SELECT at,policy FROM cycles ORDER BY at DESC LIMIT 1').fetchone()
        if previous and (at<=previous[0] or previous[1]!=result['policy_sha256']):raise ValueError('Non-increasing time or changed session policy')
        for i in result['intents']:
            end=timestamp(i['ends_at']).isoformat();level=LEVEL[i['category']]
            seen=db.execute('SELECT max(level) FROM events WHERE listing=? AND end_at=?',(i['listing_id'],end)).fetchone()[0]
            if seen is not None and seen>=level:suppressed.append(i);continue
            if len(selected)>=alarm_policy['max_per_cycle']:deferred.append(i);continue
            selected.append(i)
        result.update(new_intents=selected,suppressed=suppressed,deferred=deferred,mode='offline_simulation')
        db.execute('INSERT INTO cycles VALUES (?,?,?)',(at,result['policy_sha256'],encoded(result)))
        db.executemany('INSERT INTO events VALUES (?,?,?,?,?)',[(i['event_id'],i['listing_id'],timestamp(i['ends_at']).isoformat(),LEVEL[i['category']],at) for i in selected])
    return result

# V333: bounded local monitoring via injected snapshot reader. No live reader or transport wired.
def monitor(path,read,*,single_policy,collection_policy,costs,alarm_policy,clock,wait,stopped,max_reads,interval_seconds,authorized=False):
    reports=[]
    def tick():
        now=clock();data=read()
        if not isinstance(data,dict) or set(data)!={'snapshot','bundles'}:return {'state':'unavailable'}
        reports.append(cycle(path,data['snapshot'],single_policy,collection_policy,data['bundles'],now,costs,alarm_policy))
        return {'state':'received'}
    run=schedule_run(tick,clock=clock,wait=wait,stopped=stopped,max_reads=max_reads,interval_seconds=interval_seconds,authorized=authorized)
    return dict(schedule=run,reports=reports,notifications_sent=False,live_network=False)

# V334: explicit local CLI; no state reset, no notification dispatch.
def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='cmd',required=True)
    init=sub.add_parser('init');init.add_argument('--journal',required=True)
    c=sub.add_parser('cycle');c.add_argument('--journal',required=True)
    for k in ('snapshot','single-policy','collection-policy','bundles','costs','alarm-policy','now'):c.add_argument('--'+k,required=True)
    a=p.parse_args(argv)
    if a.cmd=='init':initialize(a.journal);return
    load=lambda f:json.loads(read_input(f))
    print(json.dumps(cycle(a.journal,load(a.snapshot),load(a.single_policy),load(a.collection_policy),load(a.bundles),a.now,load(a.costs),load(a.alarm_policy)),ensure_ascii=False))
if __name__=='__main__':main()
