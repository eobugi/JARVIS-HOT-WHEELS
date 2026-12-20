"""Unified offline market panel and durable observation journal. No network or delivery."""
import argparse, html, json, os, sqlite3
from contextlib import closing
from decimal import Decimal
from pathlib import Path
from . import market_changes_v354 as market, business_panel_v339 as panel
from .auction_watch_v119 import timestamp
from .transfer import encoded
from .workflow import digest
from .business_flow_v344 import load_local
from .collection_operator_v169 import write_html
from .opportunity_alert_v334 import LEVEL

# V355: recompute both rankings on the same captured rows; never count a listing twice.
def build(current,previous,reviews,bundles,now,costs,single_policy,collection_policy,alarm_policy,max_total_cents):
    market.check_capture(current)
    snap=current['snapshot']; auction_ids={r['id'] for r in snap['rows'] if r['format']=='auction'}
    if not isinstance(bundles,dict) or not set(bundles)<=auction_ids: raise ValueError('Auction bundles must bind auction rows')
    # V390: apply only verified, current human auction evidence to the analysis view.
    # Keep the original capture untouched; raw Browse status may be unknown.
    from .auction_lot_link_v153 import verify as verify_link
    reviewed_active=[]; auction_rows=[]
    for r in snap['rows']:
        if r['format']!='auction':continue
        b=bundles.get(r['id']); enriched=r
        if b is not None and r['status']!='ended':
            try:
                ev=b['evidence']; rev=ev['review']; link=verify_link(b['link'],ev,b['lot'],now)
                if (timestamp(ev['captured_at'])==timestamp(snap['captured_at']) and rev['active_confirmed'] is True and rev['shipping_for_destination_confirmed'] is True and rev['quantity_confirmed'] is True and all(r[k]==rev[v] for k,v in [('id','listing_id'),('title','title'),('bid_cents','bid_cents'),('shipping_cents','shipping_cents')]) and timestamp(r['ends_at'])==timestamp(rev['ends_at']) and r['declared_quantity'] in (None,link['quantity'])):
                    enriched=dict(r,status='active',declared_quantity=link['quantity']);reviewed_active.append(r['id'])
            except (ValueError,TypeError,KeyError,AttributeError,ArithmeticError):pass
        auction_rows.append(enriched)
    auction_snap=dict(snap,rows=auction_rows)
    a=panel.build(auction_snap,single_policy,collection_policy,bundles,now,costs,alarm_policy)
    f=market.run(current,previous,reviews,now,costs,max_total_cents,alarm_policy,apply_cycle_limit=False)
    return dict(schema='jarvis-market-panel-v359',as_of=now,capture_sha256=digest(encoded(current)),auction=a,fixed=f,reviewed_active_auction_ids=reviewed_active,live_network=False,notifications_sent=False,automatic_purchase=False)

# V356: explicit initialization; never silently recreate a lost journal.
def initialize(path):
    fd=os.open(path,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600);os.close(fd)
    with closing(sqlite3.connect(path)) as db,db:
        db.execute('CREATE TABLE cycles (at TEXT PRIMARY KEY, policy TEXT NOT NULL, capture BLOB NOT NULL, report BLOB NOT NULL)')
        db.execute('CREATE TABLE observed (id TEXT PRIMARY KEY, first_at TEXT NOT NULL, last_at TEXT NOT NULL)')
        db.execute('CREATE TABLE proposals (id TEXT NOT NULL, kind TEXT NOT NULL, tier INTEGER NOT NULL, total INTEGER NOT NULL, at TEXT NOT NULL REFERENCES cycles(at), PRIMARY KEY(id,kind,tier,total))')

# V357/358: persistent seen IDs, dedup by tier and best proposed total, one shared cycle limit.
def cycle(path,current,reviews,bundles,now,costs,single_policy,collection_policy,alarm_policy,max_total_cents):
    market.check_capture(current); path=Path(path)
    if not path.is_file() or path.is_symlink(): raise ValueError('Existing journal required')
    at=timestamp(current['snapshot']['captured_at']).isoformat()
    policy=digest(encoded([current['scope'],current['snapshot']['source'],costs,single_policy,collection_policy,alarm_policy,max_total_cents]))
    with closing(sqlite3.connect(path.resolve().as_uri()+'?mode=rw',uri=True)) as db,db:
        db.execute('PRAGMA foreign_keys=ON');db.execute('BEGIN IMMEDIATE')
        prior=db.execute('SELECT at,policy,capture FROM cycles ORDER BY at DESC LIMIT 1').fetchone()
        if prior and (at<=prior[0] or policy!=prior[1]):raise ValueError('Chronology or session policy changed')
        report=build(current,json.loads(prior[2]) if prior else None,reviews,bundles,now,costs,single_policy,collection_policy,alarm_policy,max_total_cents)
        seen={r[0] for r in db.execute('SELECT id FROM observed')}
        proposed=[];suppressed=[];deferred=[]
        candidates=[dict(i,kind_key='auction:'+timestamp(i['ends_at']).isoformat(),id=i['listing_id'],profit_before_tax_eur=i['profit_eur']) for i in report['auction']['intents']]
        candidates += [dict(i,kind_key='fixed') for i in report['fixed']['intents']]
        candidates.sort(key=lambda i:(-LEVEL[i['category']],-Decimal(i['profit_before_tax_eur']),i['id']))
        for i in candidates:
            tier=LEVEL[i['category']];k=i['kind_key'];total=i['current_total_cents']
            prev=db.execute('SELECT tier,total FROM proposals WHERE id=? AND kind=?',(i['id'],k)).fetchall()
            repeated=(k=='fixed' and i.get('event')=='newly_seen' and i['id'] in seen) or any(t>=tier and (k!='fixed' or p<=total) for t,p in prev)
            if repeated:suppressed.append(i);continue
            if len(proposed)>=alarm_policy['max_per_cycle']:deferred.append(i);continue
            proposed.append(i)
        report.update(proposed=proposed,suppressed=suppressed,deferred=deferred,journal_mode='offline_proposals_only')
        db.execute('INSERT INTO cycles VALUES (?,?,?,?)',(at,policy,encoded(current),encoded(report)))
        for r in current['snapshot']['rows']:
            db.execute('INSERT INTO observed VALUES (?,?,?) ON CONFLICT(id) DO UPDATE SET last_at=excluded.last_at',(r['id'],at,at))
        db.executemany('INSERT INTO proposals VALUES (?,?,?,?,?)',[(i['id'],i['kind_key'],LEVEL[i['category']],i['current_total_cents'],at) for i in proposed])
    return report

# V359: combined conservative rank and static panel. Partial estimates always separate.
def ranking(report):
    a=report['auction'];f=report['fixed']['fixed_ranking'];out=[]
    for kind,partial,rows in [('auction',False,a['single']['ranked']),('auction',False,a['collection']['ranked_full']),('auction',True,a['collection']['ranked_partial'])]:
        out.extend(dict(r,kind=kind,partial=partial) for r in rows)
    out.extend(dict(r,kind='fixed') for r in f['ranked'])
    if len({r['id'] for r in out})!=len(out):raise ValueError('Ambiguous duplicate ranking')
    return sorted(out,key=lambda r:(r['partial'],-Decimal(r['valuation']['forecast']['profit_before_tax_eur']),r['id']))

def render(report):
    if report.get('schema')!='jarvis-market-panel-v359' or any(report.get(k) is not False for k in ('live_network','notifications_sent','automatic_purchase')):raise ValueError('Offline report required')
    esc=lambda x:html.escape(str(x),quote=True)
    a=panel.render(report['auction']);fixed=report['fixed']['fixed_ranking']
    rows=''.join('<tr><td>'+esc(r['title'])+'</td><td>'+('Kup teraz' if r['kind']=='fixed' else 'Licytacja')+'</td><td>'+esc('częściowa' if r['partial'] else 'pełna')+'</td><td>'+esc(Decimal(r['current_total_cents'])/100)+' EUR</td><td>'+esc(r['valuation']['forecast']['profit_before_tax_eur'])+' EUR</td><td>'+esc(r['valuation'].get('maximum_price_eur',r['valuation'].get('maximum_bid_eur')))+' EUR</td></tr>' for r in ranking(report))
    review=''.join('<li>'+esc(r['title'])+' | '+esc(r['state'])+'</li>' for r in fixed['review_queue']+fixed['excluded'])
    proposals=report.get('proposed');items=proposals if proposals is not None else report['fixed']['intents']
    msgs=''.join('<li>'+esc(i['id'])+' | '+esc(i['sound'])+' | NIE WYSŁANO</li>' for i in items)
    changes=report['fixed']['changes']; change_rows=''.join('<li>'+esc(i['id'])+' | '+esc(i['event'])+' | '+esc(i['previous_total_cents'])+' → '+esc(i['current_total_cents'])+' centów</li>' for i in changes['events'])
    section='<section><h2>V359 | Wspólny ranking</h2><p>Prognozy offline. Pełne wyceny przed częściowymi. Limit dotyczy ceny przed dostawą.</p><div style="overflow-x:auto"><table><thead><tr><th>Oferta</th><th>Format</th><th>Wycena</th><th>Zakup z dostawą</th><th>Zysk przed podatkiem</th><th>Limit ceny</th></tr></thead><tbody>'+rows+'</tbody></table></div><h3>Kup teraz: do sprawdzenia lub odrzucone</h3><ul>'+review+'</ul><h3>Propozycje (niewysłane)</h3><ul>'+msgs+'</ul><h3>Zmiany od poprzedniego odczytu</h3><p>Brak na stronie nie oznacza sprzedaży. Nowo zauważona oferta nie oznacza nowo opublikowanej.</p><ul>'+change_rows+'</ul></section>'
    return a.replace('<title>JARVIS V339','<title>JARVIS V359',1).replace('<h1>JARVIS HOT WHEELS | V339','<h1>JARVIS HOT WHEELS | V359',1).replace('</header>','</header>'+section,1)

def saved_report(path,at):
    path=Path(path)
    if not path.is_file() or path.is_symlink():raise ValueError('Existing journal required')
    with closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True)) as db:
        row=db.execute('SELECT report FROM cycles WHERE at=?',(timestamp(at).isoformat(),)).fetchone()
    if row is None:raise ValueError('Unknown capture time')
    return json.loads(row[0])

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='cmd',required=True)
    i=sub.add_parser('init');i.add_argument('--journal',required=True)
    c=sub.add_parser('cycle');c.add_argument('--journal',required=True)
    for k in ('current','reviews','bundles','now','costs','single-policy','collection-policy','alarm-policy'):c.add_argument('--'+k,required=True)
    c.add_argument('--max-total-cents',required=True,type=int);c.add_argument('--html',required=True)
    e=sub.add_parser('export');e.add_argument('--journal',required=True);e.add_argument('--captured-at',required=True);e.add_argument('--html',required=True)
    a=p.parse_args(argv)
    if a.cmd=='init':initialize(a.journal);return
    if os.path.lexists(a.html):raise FileExistsError(a.html)
    if a.cmd=='export':write_html(a.html,render(saved_report(a.journal,a.captured_at)));return
    report=cycle(a.journal,load_local(a.current),load_local(a.reviews),load_local(a.bundles),a.now,load_local(a.costs),load_local(a.single_policy),load_local(a.collection_policy),load_local(a.alarm_policy),a.max_total_cents)
    write_html(a.html,render(report))
if __name__=='__main__':main()
