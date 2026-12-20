"""V86 local operations desk, with cancellation, re-review, storage and monthly reports."""
import argparse,json,html
from pathlib import Path
from . import listing_register_v77 as listings,order_record_v78 as order,shipment_record_v79 as shipping,returns_record_v80 as returns
from .transfer import encoded,write_new
from .workflow import digest,read_input
from .stock_verify_v72 import verified_files
from app.monitor import Monitor
from app.corrections import Corrections
from app.locations import Locations
from app.dispatch import Dispatch
from app.search import iso
from app.stock import eur
from . import cancellation_v82 as cancel,relist_review_v83 as relist,storage_v84 as storage,monthly_v85 as months
from .draft_batch_v75 import verify_batch


def replay(receipt,batch,ledger):
    listings.fields(ledger,'schema base_sha256 as_of events confirmed');listings.confirmed(ledger)
    if ledger['schema'] not in ('jarvis-operations-v81','jarvis-operations-v86') or not isinstance(ledger['events'],list) or len(ledger['events'])>10000:raise ValueError('Invalid event ledger')
    end=iso(ledger['as_of']);cat,stock,base,first=listings.base(receipt,batch)
    try:
        if base!=ledger['base_sha256'] or end<iso(first):raise ValueError('Wrong base or date')
        monitor=Monitor(stock);corrections=Corrections(stock);loc=Locations(stock);dispatch=Dispatch(stock)
        orders={};packages={};registered=[];event_ids=set();last=iso(first)
        cancellations=[];reviews=[];moves=[]
        _,_,names,verified_data,verified_manifest=verify_batch(receipt,batch)
        if digest(encoded(verified_manifest))!=base:raise ValueError("Base changed during replay")
        used_photos={e["sha256"] for entries in names.values() for _,e in entries}
        # Reserve all initial individual photos, including reviewed but unpriced items.
        used_photos.update(e["sha256"] for row in json.loads(verified_data["review.json"])["rows"] for e in row["photos"])
        for e in ledger['events']:
            if not isinstance(e,dict) or not isinstance(e.get('on'),str):raise ValueError('Invalid event')
            day=iso(e['on'])
            if not last<=day<=end:raise ValueError('Events must be chronological and not future-dated')
            last=day;t=e.get('type')
            if t=='listing':registered.append(listings.listing(stock,e))
            elif t=='order':order.record(stock,monitor,e,orders)
            elif t=='shipment':shipping.record(dispatch,e,orders,packages)
            elif t in ('adjustment','return'):
                if e.get('event_id') in event_ids:raise ValueError('Repeated adjustment/return event ID')
                returns.record(stock,monitor,corrections,e);event_ids.add(e['event_id'])
            elif t in ('cancellation','relist_review','storage'):
                if ledger['schema']!='jarvis-operations-v86':raise ValueError('New events require V86 schema')
                if e.get('event_id') in event_ids:raise ValueError('Repeated event ID')
                if t=='cancellation':cancellations.append(cancel.record(stock,corrections,e))
                elif t=='relist_review':reviews.append(relist.record(stock,e,used_photos))
                else:moves.append(storage.record(loc,e))
                event_ids.add(e['event_id'])
            else:raise ValueError('Unsupported event type')
        if cat.db.execute('PRAGMA integrity_check').fetchall()!=[('ok',)] or cat.db.execute('PRAGMA foreign_key_check').fetchall():raise ValueError('DB integrity failure')
        # Actual recorded money only, with residual inventory cost separately disclosed.
        sales=[];total=0
        for line,sku,sold,gross,fees,ship,pack,other,cost in cat.db.execute('SELECT s.line_id,s.sku,s.sold_on,s.gross,s.fees,s.shipping,s.packing,s.other,u.cost FROM sales s JOIN units u USING(sku) ORDER BY s.line_id'):
            r,f,o=cat.db.execute('SELECT COALESCE(SUM(refund),0),COALESCE(SUM(fee_credit),0),COALESCE(SUM(other),0) FROM adjustments WHERE line_id=?',(line,)).fetchone()
            returned=cat.db.execute('SELECT cost,new_sku FROM stock_returns WHERE line_id=?',(line,)).fetchone();credit=returned[0] if returned else 0
            profit=gross-r-fees+f-ship-pack-other-o-cost+credit;total+=profit
            sales.append(dict(line_id=line,sku=sku,sold_on=sold,gross_eur=eur(gross),refund_eur=eur(r),fees_eur=eur(fees),fee_credit_eur=eur(f),shipping_eur=eur(ship),packing_eur=eur(pack),other_eur=eur(other+o),cost_eur=eur(cost-credit),profit_eur=eur(profit),returned_sku=returned[1] if returned else None))
        # Cross-check the legacy financial ledger, not forecasts.
        legacy=monitor.report(ledger['as_of'])
        if legacy['recorded_profit_before_tax_eur']!=eur(total):raise ValueError('Ledger profit mismatch')
        inventory=stock.all();residual=sum(x[0] for x in cat.db.execute("SELECT cost FROM units WHERE status!='sold'"))
        # All acquisition cost is either net cost of sold units or residual stock.
        from decimal import Decimal
        if sum(Decimal(r['cost_eur']) for r in sales)+Decimal(eur(residual))!=Decimal(eur(cat.db.execute('SELECT COALESCE(SUM(total),0) FROM purchases').fetchone()[0])):raise ValueError('Inventory cost does not reconcile')
        result=dict(schema='jarvis-operations-report-v86',as_of=ledger['as_of'],base_sha256=base,ledger_sha256=digest(encoded(ledger)),listings=registered,orders=list(orders.values()),packages=list(packages.values()),sales=sales,dispatch=dispatch.rows(),inventory=inventory,recorded_profit_before_tax_eur=eur(total),remaining_inventory_cost_eur=eur(residual),source_verified=False,production_imported=False,remote_actions=False,warning='Manually declared amounts only; no bank reconciliation, taxes, live eBay or physical verification.')
        canceled={c['line_id'] for c in cancellations}
        for row in result['dispatch']:
            if row['line_id'] in canceled:row['status']='cancelled'
        result.update(cancellations=cancellations,relist_reviews=reviews,storage_moves=moves,storage=storage.view(loc,dispatch),monthly=months.monthly(cat.db,ledger['as_of'],eur(total)))
        return result
    finally:cat.close()

def export(receipt,batch,ledger,out):
    result=replay(receipt,batch,ledger);folder=Path(out);folder.mkdir(mode=0o700)
    write_new(folder/'ledger.json',ledger);write_new(folder/'report.json',result)
    (folder/'report.html').write_text(render(result),encoding='utf-8');write_new(folder/'manifest.json',{n:digest((folder/n).read_bytes()) for n in ('ledger.json','report.json','report.html')});return result

def render(result):
    esc=lambda v:html.escape(str(v),quote=True)
    def table(title,rows,cols):
        head=''.join('<th>'+esc(label)+'</th>' for _,label in cols)
        body=''.join('<tr>'+''.join('<td>'+esc(r.get(k,''))+'</td>' for k,_ in cols)+'</tr>' for r in rows)
        return '<section><h2>'+esc(title)+'</h2><table><thead><tr>'+head+'</tr></thead><tbody>'+body+'</tbody></table></section>'
    return ('<!doctype html><html lang="pl"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'"><title>JARVIS V86</title><style>body{font:16px system-ui;max-width:1100px;margin:2rem auto;padding:1rem;background:#f8fafc;color:#182432}section{overflow:auto;background:white;margin:1rem 0;padding:1rem;border:1px solid #d5dce5;border-radius:8px}table{border-collapse:collapse;width:100%}td,th{text-align:left;padding:.6rem;border-bottom:1px solid #ddd}h1,h2{margin-top:0}</style>'
        +'<h1>JARVIS | Panel operacji lokalnych</h1><p>Stan na '+esc(result['as_of'])+'</p><p>Zapisany zysk przed podatkiem: '+esc(result['recorded_profit_before_tax_eur'])+' EUR. Pozostały koszt magazynu: '+esc(result['remaining_inventory_cost_eur'])+' EUR.</p>'
        +table('Zamówienia',result['orders'],[('order_id','Zamówienie'),('on','Data'),('lines','Pozycje')])
        +table('Zarejestrowane paczki',result['packages'],[('package_id','Paczka'),('order_id','Zamówienie'),('on','Data'),('lines','Pozycje')])
        +table('Do wysyłki',result['storage']['pick_queue'],[('line_id','Pozycja'),('sku','SKU'),('name','Model'),('location','Półka')])
        +table('Magazyn',result['storage']['active'],[('sku','SKU'),('name','Model'),('status','Stan'),('location','Półka'),('cost_eur','Koszt EUR')])
        +table('Zarejestrowane oferty',result['listings'],[('sku','SKU'),('listing_id','ID eBay')])
        +table('Sprzedaż i zwroty',result['sales'],[('line_id','Pozycja'),('sku','SKU'),('gross_eur','Wpływ'),('refund_eur','Zwrot'),('profit_eur','Zysk')])
        +table('Anulowania',result['cancellations'],[('line_id','Pozycja'),('new_sku','Nowe SKU'),('on','Data')])
        +table('Ponownie sprawdzone sztuki',[dict(sku=r['sku'],on=r['on'],title=r['draft']['title'],price=r['draft']['price_eur']) for r in result['relist_reviews']],[('sku','SKU'),('on','Data'),('title','Szkic DE'),('price','Cena ofertowa EUR')])
        +table('Miesiące według dat zdarzeń',result['monthly'],[('month','Miesiąc'),('gross_eur','Wpływ EUR'),('refund_eur','Zwrot EUR'),('result_eur','Wynik EUR'),('purchases_eur','Zakupy EUR'),('partial_month','Niepełny okres')])
        +'<p>'+esc(result['warning'])+'</p><p>Panel tylko do odczytu. Brak publikacji i działań zdalnych.</p></html>')

def verify_export(receipt,batch,folder):
    data,manifest=verified_files(folder,('ledger.json','report.json','report.html'))
    ledger=json.loads(data['ledger.json']);result=replay(receipt,batch,ledger)
    if result!=json.loads(data['report.json']) or render(result).encode('utf-8')!=data['report.html']:raise ValueError('Report does not match replay')
    return ledger,result

def extend(receipt,batch,previous,ledger,out):
    old_report=json.loads(read_input(Path(previous)/'report.json'))
    if old_report.get('schema')=='jarvis-operations-report-v81':
        from .operations_v81 import verify_export as verify_v81
        old,_=verify_v81(receipt,batch,previous)
    else:old,_=verify_export(receipt,batch,previous)
    if old['schema']=='jarvis-operations-v86' and ledger.get('schema')!='jarvis-operations-v86':raise ValueError('Schema downgrade not permitted')
    if ledger.get('base_sha256')!=old['base_sha256'] or iso(ledger['as_of'])<iso(old['as_of']) or ledger.get('events',[])[:len(old['events'])]!=old['events']:
        raise ValueError('Previous events cannot be rewritten')
    if any(iso(e['on'])<iso(old['as_of']) for e in ledger['events'][len(old['events']):]):raise ValueError('New events predate previous report')
    return export(receipt,batch,ledger,out)

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('receipt');p.add_argument('batch');p.add_argument('ledger');p.add_argument('--out',required=True);p.add_argument('--previous');a=p.parse_args();ledger=json.loads(read_input(a.ledger));result=extend(a.receipt,a.batch,a.previous,ledger,a.out) if a.previous else export(a.receipt,a.batch,ledger,a.out);print(json.dumps(result,ensure_ascii=False))
if __name__=='__main__':main()
