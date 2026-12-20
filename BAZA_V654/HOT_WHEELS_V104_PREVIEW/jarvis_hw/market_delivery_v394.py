"""V390–394: synthetic-only bridge from the latest V369 market cycle to Pushover.
No external HTTP, real credentials or production queue. Acceptance is simulated only.
"""
import argparse
import json
import sqlite3
import urllib.parse
from contextlib import closing
from decimal import Decimal
from pathlib import Path
from . import delivery_queue_v125 as queue, market_panel_v359 as panel, market_changes_v354 as market, pushover_v127 as pushover
from .auction_watch_v119 import timestamp
from .opportunity_alert_v334 import LEVEL, SOUNDS
from .transfer import encoded
from .workflow import digest

SCHEMA='jarvis-market-delivery-simulation-v394'
MAX_AGE=120
MARKER=dict(schema=SCHEMA,as_of='2000-01-01T00:00:00Z',marker=True)
MARKER['event_id']=digest(encoded(MARKER))

# V390: Bind proposals to a specific committed, synthetic monitor cycle.
def head(journal):
    p=Path(journal)
    if not p.is_file() or p.is_symlink(): raise ValueError('Existing monitoring journal required')
    with closing(sqlite3.connect(p.resolve().as_uri()+'?mode=ro',uri=True)) as db:
        db.execute('BEGIN')
        if db.execute('SELECT version FROM monitor_version').fetchall()!=[(369,)]: raise ValueError('Wrong journal')
        row=db.execute('SELECT at, capture, report FROM cycles ORDER BY at DESC LIMIT 1').fetchone()
        if row is None: raise ValueError('No monitor cycle')
        at,raw,raw_report=row
        cap,report=json.loads(raw),json.loads(raw_report)
        market.check_capture(cap)
        if encoded(cap)!=raw or encoded(report)!=raw_report or at!=timestamp(cap['snapshot']['captured_at']).isoformat() or report['capture_sha256']!=digest(raw): raise ValueError('Cycle binding mismatch')
        if cap['snapshot']['source']!='synthetic_fixture' or report.get('sold_vault_mode')!='simulation' or report.get('journal_mode')!='v369_offline_proposals_only' or any(report.get(k) is not False for k in ('notifications_sent','live_network','automatic_purchase')): raise ValueError('Synthetic simulation only')
        expected=[(i['id'],i['kind_key'],LEVEL[i['category']],i['current_total_cents']) for i in report['proposed']]
        if sorted(expected)!=sorted(db.execute('SELECT id,kind,tier,total FROM proposals WHERE at=?',(at,)).fetchall()): raise ValueError('Proposal ledger mismatch')
    return cap,report,digest(encoded([str(p.resolve()),at,digest(raw),digest(raw_report)]))

def fresh(cap,report,now):
    at=market.check_capture(cap); t=timestamp(now); analysed=timestamp(report['as_of'])
    return at<=analysed<=t and (t-at).total_seconds()<=MAX_AGE and t.date()==analysed.date()

# V391: Render only values independently matched to the saved ranking and capture.
def intents(journal,now):
    cap,report,h=head(journal)
    if not fresh(cap,report,now): raise ValueError('Stale/future market cycle')
    rows={r['id']:r for r in cap['snapshot']['rows']}
    rank={r['id']:r for r in panel.ranking(report)}
    out=[]
    for i in report['proposed']:
        r=rows[i['id']]; d=rank[i['id']]; v=d['valuation']; category=i['category']; t=timestamp(now)
        profit=Decimal(v['forecast']['profit_before_tax_eur'])
        end=timestamp(r['ends_at']) if r['ends_at'] else None
        remaining=int((end-t).total_seconds()) if end else None
        fixed=r['format']=='fixed'
        if (d['kind']!=r['format'] or i['kind_key']!=('fixed' if fixed else 'auction:'+end.isoformat()) or i['url']!=r['url'] or d['url']!=r['url'] or market.total(r)!=i['current_total_cents'] or d['current_total_cents']!=i['current_total_cents'] or Decimal(i['profit_before_tax_eur'])!=profit or not profit.is_finite() or profit<=0 or i['sound']!=SOUNDS[category] or i['delivery_status']!='not_sent' or r['status']=='ended' or (not fixed and r['status']!='active' and r['id'] not in report.get('reviewed_active_auction_ids',[])) or (category!='interesting' and d['partial']) or (category=='urgent' and (fixed or end is None))): raise ValueError('Proposal does not match ranking')
        if remaining is not None and remaining<60: continue
        ceiling=v.get('maximum_price_eur',v.get('maximum_bid_eur'))
        if ceiling is None or Decimal(ceiling)<Decimal(r['bid_cents'])/100: raise ValueError('Invalid purchase ceiling')
        quantity=v.get('quantity',1);priced=v.get('priced',1)
        title=' '.join(r['title'].split())[:220]
        msg=(f'SYMULACJA | {title}\nZakup z dostawą: {Decimal(market.total(r))/100:.2f} EUR\n'
             f'Zysk prognozowany przed podatkiem: {profit:.2f} EUR\nLimit ceny bez dostawy: {ceiling} EUR\n'
             f'Wycena: {priced}/{quantity} szt. | '+('Kup teraz' if fixed else 'Licytacja')+f'\n{r["url"]}\nWymaga ręcznej weryfikacji. Dane testowe.')
        if len(msg)>1024: raise ValueError('Message too long')
        item=dict(schema=SCHEMA,head=h,as_of=report['as_of'],listing_id=r['id'],category=category,sound=SOUNDS[category],priority='urgent' if category=='urgent' else 'normal',ends_at=r['ends_at'],message=msg,profit_eur=str(profit),current_total_cents=market.total(r),maximum_price_eur=ceiling,quantity=quantity,priced=priced,url=r['url'])
        item['event_id']=digest(encoded(item));out.append(item)
    return out

# V392: use V125 state machine, isolated from real auction delivery journals.
def initialize(path):
    if Path(path).exists() or Path(path).is_symlink(): raise FileExistsError(path)
    with queue.db(path,initialize=True) as db:
        db.execute('INSERT INTO outbox VALUES (?,?,?,0,?,NULL,NULL,NULL)',(MARKER['event_id'],encoded(MARKER),'pending',MARKER['as_of']))

def _rows(db):
    rows=queue.checked_rows(db)
    markers=[r for r in rows if r['id']==MARKER['event_id']]
    if len(markers)!=1 or markers[0]['intent']!=MARKER or markers[0]['state']!='pending':raise ValueError('Simulation marker missing')
    rows=[r for r in rows if r['id']!=MARKER['event_id']]
    for r in rows:
        i=r['intent']
        if i.get('schema')!=SCHEMA or digest(encoded({k:v for k,v in i.items() if k!='event_id'}))!=r['id'] or (r['provider_id'] and not r['provider_id'].isascii()): raise ValueError('Not a V394 simulation queue')
    return rows

def sync(path,journal,now):
    if Path(path).resolve()==Path(journal).resolve(): raise ValueError('Separate queue required')
    selected=intents(journal,now);added=0
    with queue.db(path) as db:
        existing={r['id']:r for r in _rows(db)}
        for i in selected:
            if i['event_id'] in existing:
                if existing[i['event_id']]['intent']!=i: raise ValueError('Conflicting simulation intent')
            else:
                db.execute('INSERT INTO outbox VALUES (?,?,?,0,?,NULL,NULL,NULL)',(i['event_id'],encoded(i),'pending',now));added+=1
    return added

# V393: exercise existing Pushover serializer with a private, in-process fake HTTP handler.
# No injectable request function and no os.environ access.
def simulate_transport(i,remaining):
    env={'JARVIS_PUSHOVER_TOKEN':'T'*30,'JARVIS_PUSHOVER_USER':'U'*30,'JARVIS_PUSHOVER_DEVICE':'simulation'}
    calls=[]
    def request(req):
        fields=urllib.parse.parse_qs(req.data.decode());calls.append(req.full_url)
        if req.full_url==pushover.VALIDATE: return 200,b'{"status":1,"devices":["simulation"]}',{}
        if req.full_url!=pushover.URL or fields.get('message')!=[i['message']] or fields.get('sound')!=[i['sound']] or fields.get('priority')!=['2' if i['priority']=='urgent' else '0']: raise ValueError('Unexpected synthetic request')
        return 200,encoded(dict(status=1,request=i['event_id'][:30],receipt=i['event_id'][:30])),{}
    result=pushover.send(i['message'],i['priority'],authorized=True,request=request,env=env,remaining=remaining,sound=i['sound'],monotonic=lambda:0)
    if result['state']=='accepted' and calls!=[pushover.VALIDATE,pushover.URL]: raise ValueError('Unexpected mock sequence')
    return result

# V394: latest head and time checked again after reservation; no replay after unknown.
def dispatch(path,journal,now,*,clock=None):
    if Path(path).resolve()==Path(journal).resolve(): raise ValueError('Separate queue required')
    t=timestamp(now);ident=queue.identity(path);results=[]
    with queue.db(path,expected_identity=ident) as db: rows=_rows(db)
    for e in sorted(rows,key=lambda x:(-LEVEL[x['intent']['category']],x['id'])):
        if e['state']!='pending': continue
        at=clock() if clock else now
        if timestamp(at)<t: raise ValueError('Clock moved backward')
        t=timestamp(at)
        if not queue.claim(path,e['id'],at,expected=e,expected_identity=ident):continue
        claimed=dict(e,state='sending',attempts=e['attempts']+1,changed=at,next_at=None)
        i=e['intent']; state='expired'; provider=None
        try:
            current=clock() if clock else at
            if timestamp(current)<t:raise ValueError('Clock moved backward after claim')
            at=current;t=timestamp(at)
            valid={x['event_id']:x for x in intents(journal,at)}
        except (ValueError,KeyError,sqlite3.Error):valid={}
        if valid.get(e['id'])==i:
            remaining=int((timestamp(i['ends_at'])-t).total_seconds()) if i['ends_at'] else None
            try:
                reply=simulate_transport(i,remaining)
                state=reply['state'] if reply['state'] in ('accepted','failed','unknown') else 'unknown'
                if state=='accepted':provider='SIM'+reply['provider_id']
            except Exception:state='unknown'
        queue.finish(path,e['id'],at,state,provider_id=provider,note='SIMULATION ONLY',expected=claimed,expected_identity=ident)
        results.append(dict(event_id=e['id'],state='simulated_'+state))
    return dict(schema=SCHEMA,results=results,notifications_sent=False,live_network=False,physical_delivery_verified=False)

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='cmd',required=True)
    for cmd in ('init','sync','dispatch'):
        a=sub.add_parser(cmd);a.add_argument('--queue',required=True)
        if cmd!='init':a.add_argument('--journal',required=True);a.add_argument('--now',required=True)
    a=p.parse_args(argv)
    if a.cmd=='init':initialize(a.queue)
    elif a.cmd=='sync':print(json.dumps(dict(added=sync(a.queue,a.journal,a.now),notifications_sent=False)))
    else:print(json.dumps(dispatch(a.queue,a.journal,a.now)))
if __name__=='__main__':main()
