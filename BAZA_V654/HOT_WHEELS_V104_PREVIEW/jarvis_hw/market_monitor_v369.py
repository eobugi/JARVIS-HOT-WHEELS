"""Bounded local market monitoring. Never contacts eBay or sends notifications."""
import argparse, json, os, sqlite3
from contextlib import closing
from decimal import Decimal
from pathlib import Path
from . import market_data_v364 as vault, market_panel_v359 as panel, market_changes_v354 as market
from .auction_watch_v119 import timestamp
from .browse_envelope_v250 import validate_page
from .browse_transport_v251 import decode_response
from .opportunity_alert_v334 import LEVEL, SOUNDS, validate_policy
from .transfer import encoded
from .workflow import digest
from .business_flow_v344 import load_local
from .collection_operator_v169 import write_html

# V365: durable journal and reviewed-sale evidence, independently initialized.
def initialize(path):
    panel.initialize(path)
    with closing(sqlite3.connect(path)) as db,db:
        db.execute('CREATE TABLE monitor_version (version INTEGER NOT NULL)')
        db.execute('INSERT INTO monitor_version VALUES (369)')

# V366/367: reconstruct bounded page plans rather than follow remote links.
def page_plans(query,category,*,limit=20,max_pages=3,sort='newlyListed'):
    if type(max_pages) is not int or not 1<=max_pages<=10:raise ValueError('Page budget must be 1..10')
    return [vault.browse_plan(query,category,limit=limit,offset=i*limit,sort=sort) for i in range(max_pages)]

def capture_pages(pages,now,query,category,*,limit=20,max_pages=3,sort='newlyListed',source):
    plans=page_plans(query,category,limit=limit,max_pages=max_pages,sort=sort)
    if not isinstance(pages,list) or not 1<=len(pages)<=len(plans):raise ValueError('Invalid page count')
    if source not in ('synthetic_fixture','authorized_export','manual_review'):raise ValueError('Explicit source required')
    rows={};hashes=[];skipped=0;first=last=None;more=True
    scope='DE:pages:'+digest(encoded([p['scope'] for p in plans]))
    for i,(p,plan) in enumerate(zip(pages,plans)):
        if not isinstance(p,dict) or set(p)!={'plan','raw','captured_at'} or p['plan']!=plan or not more:raise ValueError('Unexpected page plan or continuation')
        at=timestamp(p['captured_at'])
        if last is not None and at<last:raise ValueError('Out of order page capture')
        first=at if first is None else first;last=at
        raw=p['raw'];cap=market.intake(raw,p['captured_at'],now,source,scope,accept_best_offer=True)
        data=decode_response(raw);items=validate_page(data)
        if len(items)>limit or ('offset' in data and (type(data['offset']) is not int or data['offset']!=plan['offset'])) or ('limit' in data and (type(data['limit']) is not int or data['limit']!=limit)):raise ValueError('Page metadata mismatch')
        hashes.append(cap['raw_sha256']);skipped+=cap['skipped'];more=cap['has_next']
        for r in cap['snapshot']['rows']:
            if r['id'] in rows and rows[r['id']]!=r:raise ValueError('Conflicting listing across pages')
            rows[r['id']]=r
    # An incomplete prefix must be explicit, not mistaken for full search results.
    if more and len(pages)<len(plans):raise ValueError('Incomplete page batch')
    result=dict(schema='jarvis-market-capture-v350',snapshot=dict(schema='jarvis-auction-snapshot-v119',captured_at=first.isoformat(),source=source,rows=list(rows.values())),scope=scope,raw_sha256=digest(encoded(hashes)),has_next=more,skipped=skipped,source_authenticated=False)
    market.check_capture(result)
    return result

# V368: deferred proposals revalued from the current reviewed snapshot, never replay old prices.
def fixed_retry(report,prior,policy,occupied):
    if not prior:return []
    pending={i['id']:i for i in prior.get('deferred',[]) if i['kind_key']=='fixed'}
    result=[]
    for d in report['fixed']['fixed_ranking']['ranked']:
        old=pending.get(d['id'])
        if old is None or d['id'] in occupied or d['title']!=old['title'] or d['current_total_cents']>old['current_total_cents']:continue
        profit=Decimal(d['valuation']['forecast']['profit_before_tax_eur'])
        if profit*100<policy['min_profit_cents']:continue
        category='exceptional' if not d['partial'] and profit*100>=policy['exceptional_profit_cents'] else 'interesting'
        result.append(dict(id=d['id'],url=d['url'],title=d['title'],event='deferred_revalidated',drop_cents=None,category=category,sound=SOUNDS[category],profit_before_tax_eur=str(profit),current_total_cents=d['current_total_cents'],delivery_status='not_sent',review_required=True,kind_key='fixed'))
    return result

def cycle(path,sales,current,reviews,bundles,now,costs,single_policy,collection_policy,alarm_policy,max_total_cents,*,mode,revaluation=False):
    if type(revaluation) is not bool:raise ValueError('Explicit revaluation flag required')
    market.check_capture(current);validate_policy(alarm_policy);path=Path(path)
    if not path.is_file() or path.is_symlink():raise ValueError('Existing V369 journal required')
    at=timestamp(current['snapshot']['captured_at']).isoformat()
    policy=digest(encoded([current['scope'],current['snapshot']['source'],costs,single_policy,collection_policy,alarm_policy,max_total_cents,mode,str(Path(sales).resolve())]))
    with closing(sqlite3.connect(path.resolve().as_uri()+'?mode=rw',uri=True)) as db,db:
        db.execute('PRAGMA foreign_keys=ON');db.execute('BEGIN IMMEDIATE')
        if db.execute('SELECT version FROM monitor_version').fetchall()!=[(369,)]:raise ValueError('Journal version mismatch')
        prior=db.execute('SELECT at,policy,capture,report FROM cycles ORDER BY at DESC LIMIT 1').fetchone()
        if prior and (at<=prior[0] or policy!=prior[1]):raise ValueError('Chronology or session policy changed')
        report=vault.build(sales,current,json.loads(prior[2]) if prior else None,reviews,bundles,now,costs,single_policy,collection_policy,alarm_policy,max_total_cents,mode=mode)
        if prior and timestamp(now)<timestamp(json.loads(prior[3])['as_of']):raise ValueError('Analysis time moved backward')
        seen={r[0] for r in db.execute('SELECT id FROM observed')}
        proposed=[];suppressed=[];deferred=[]
        candidates=[dict(i,kind_key='auction:'+timestamp(i['ends_at']).isoformat(),id=i['listing_id'],profit_before_tax_eur=i['profit_eur']) for i in report['auction']['intents']]
        candidates += [dict(i,kind_key='fixed') for i in report['fixed']['intents']]
        candidates += fixed_retry(report,json.loads(prior[3]) if prior else None,alarm_policy,{i['id'] for i in candidates})
        if revaluation:
            from .revaluation_v389 import candidates as revaluation_candidates
            extra=revaluation_candidates(report,json.loads(prior[3]) if prior else None,current,json.loads(prior[2]) if prior else None,alarm_policy,{i['id'] for i in candidates})
            candidates += extra
            report['revaluation_candidates']=extra

        candidates.sort(key=lambda i:(-LEVEL[i['category']],-Decimal(i['profit_before_tax_eur']),i['id']))
        for i in candidates:
            tier=LEVEL[i['category']];k=i['kind_key'];total=i['current_total_cents']
            prev=db.execute('SELECT tier,total FROM proposals WHERE id=? AND kind=?',(i['id'],k)).fetchall()
            repeated=(k=='fixed' and i.get('event')=='newly_seen' and i['id'] in seen) or any(t>=tier and (k!='fixed' or p<=total) for t,p in prev)
            if repeated:suppressed.append(i);continue
            if len(proposed)>=alarm_policy['max_per_cycle']:deferred.append(i);continue
            proposed.append(i)
        report.update(proposed=proposed,suppressed=suppressed,deferred=deferred,journal_mode='v369_offline_proposals_only')
        db.execute('INSERT INTO cycles VALUES (?,?,?,?)',(at,policy,encoded(current),encoded(report)))
        for r in current['snapshot']['rows']:
            db.execute('INSERT INTO observed VALUES (?,?,?) ON CONFLICT(id) DO UPDATE SET last_at=excluded.last_at',(r['id'],at,at))
        db.executemany('INSERT INTO proposals VALUES (?,?,?,?,?)',[(i['id'],i['kind_key'],LEVEL[i['category']],i['current_total_cents'],at) for i in proposed])
    return report

# V369: bounded replay of saved captures; no injectable live reader or transport.
def replay(path,sales,frames,*,costs,single_policy,collection_policy,alarm_policy,max_total_cents,mode):
    if not isinstance(frames,list) or not 1<=len(frames)<=100:raise ValueError('Replay limit 1..100')
    reports=[]
    for frame in frames:
        if not isinstance(frame,dict) or set(frame)!={'current','reviews','bundles','now'}:raise ValueError('Invalid saved frame')
        reports.append(cycle(path,sales,frame['current'],frame['reviews'],frame['bundles'],frame['now'],costs,single_policy,collection_policy,alarm_policy,max_total_cents,mode=mode))
    return reports

def render(report):
    return vault.render(report).replace('</header>','</header><section><h2>V369 | Monitoring lokalny</h2><p>Propozycje odroczone: '+str(len(report['deferred']))+'. Żadne powiadomienie nie zostało wysłane.</p></section>',1)

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='cmd',required=True)
    i=sub.add_parser('init');i.add_argument('--journal',required=True)
    c=sub.add_parser('cycle');c.add_argument('--journal',required=True);c.add_argument('--vault',required=True);c.add_argument('--mode',choices=['simulation','reviewed'],required=True);c.add_argument('--max-total-cents',required=True,type=int);c.add_argument('--html',required=True)
    for k in ('current','reviews','bundles','now','costs','single-policy','collection-policy','alarm-policy'):c.add_argument('--'+k,required=True)
    a=p.parse_args(argv)
    if a.cmd=='init':initialize(a.journal);return
    if os.path.lexists(a.html):raise FileExistsError(a.html)
    report=cycle(a.journal,a.vault,load_local(a.current),load_local(a.reviews),load_local(a.bundles),a.now,load_local(a.costs),load_local(a.single_policy),load_local(a.collection_policy),load_local(a.alarm_policy),a.max_total_cents,mode=a.mode)
    write_html(a.html,render(report))
if __name__=='__main__':main()
