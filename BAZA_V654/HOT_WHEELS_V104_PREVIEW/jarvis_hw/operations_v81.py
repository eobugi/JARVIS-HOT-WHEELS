"""Rebuild isolated local operations from a reviewed V75 base and ordered event ledger."""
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


def replay(receipt,batch,ledger):
    listings.fields(ledger,'schema base_sha256 as_of events confirmed');listings.confirmed(ledger)
    if ledger['schema']!='jarvis-operations-v81' or not isinstance(ledger['events'],list) or len(ledger['events'])>10000:raise ValueError('Invalid event ledger')
    end=iso(ledger['as_of']);cat,stock,base,first=listings.base(receipt,batch)
    try:
        if base!=ledger['base_sha256'] or end<iso(first):raise ValueError('Wrong base or date')
        monitor=Monitor(stock);corrections=Corrections(stock);Locations(stock);dispatch=Dispatch(stock)
        orders={};packages={};registered=[];event_ids=set();last=iso(first)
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
        result=dict(schema='jarvis-operations-report-v81',as_of=ledger['as_of'],base_sha256=base,ledger_sha256=digest(encoded(ledger)),listings=registered,orders=list(orders.values()),packages=list(packages.values()),sales=sales,dispatch=dispatch.rows(),inventory=inventory,recorded_profit_before_tax_eur=eur(total),remaining_inventory_cost_eur=eur(residual),source_verified=False,production_imported=False,remote_actions=False,warning='Manually declared amounts only; no bank reconciliation, taxes, live eBay or physical verification.')
        return result
    finally:cat.close()

def export(receipt,batch,ledger,out):
    result=replay(receipt,batch,ledger);folder=Path(out);folder.mkdir(mode=0o700)
    write_new(folder/'ledger.json',ledger);write_new(folder/'report.json',result)
    (folder/'report.html').write_text(render(result),encoding='utf-8');write_new(folder/'manifest.json',{n:digest((folder/n).read_bytes()) for n in ('ledger.json','report.json','report.html')});return result

def render(result):
    esc=lambda v:html.escape(str(v),quote=True)
    rows=''.join('<tr>'+''.join('<td>'+esc(r[k])+'</td>' for k in ('line_id','sku','gross_eur','refund_eur','profit_eur'))+'</tr>' for r in result['sales'])
    page='<!doctype html><html lang="pl"><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="default-src \'none\'"><title>JARVIS V81</title><h1>Rozliczenie lokalne</h1><p>Zapisany zysk przed podatkiem: '+esc(result['recorded_profit_before_tax_eur'])+' EUR</p><p>Koszt pozostałego magazynu: '+esc(result['remaining_inventory_cost_eur'])+' EUR</p><table><tr><th>Pozycja</th><th>SKU</th><th>Wpływ</th><th>Zwrot</th><th>Zysk</th></tr>'+rows+'</table><p>'+esc(result['warning'])+'</p></html>'
    return page

def verify_export(receipt,batch,folder):
    data,manifest=verified_files(folder,('ledger.json','report.json','report.html'))
    ledger=json.loads(data['ledger.json']);result=replay(receipt,batch,ledger)
    if result!=json.loads(data['report.json']) or render(result).encode('utf-8')!=data['report.html']:raise ValueError('Report does not match replay')
    return ledger,result

def extend(receipt,batch,previous,ledger,out):
    old,_=verify_export(receipt,batch,previous)
    if ledger.get('base_sha256')!=old['base_sha256'] or iso(ledger['as_of'])<iso(old['as_of']) or ledger.get('events',[])[:len(old['events'])]!=old['events']:
        raise ValueError('Previous events cannot be rewritten')
    if any(iso(e['on'])<iso(old['as_of']) for e in ledger['events'][len(old['events']):]):raise ValueError('New events predate previous report')
    return export(receipt,batch,ledger,out)

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('receipt');p.add_argument('batch');p.add_argument('ledger');p.add_argument('--out',required=True);p.add_argument('--previous');a=p.parse_args();ledger=json.loads(read_input(a.ledger));result=extend(a.receipt,a.batch,a.previous,ledger,a.out) if a.previous else export(a.receipt,a.batch,ledger,a.out);print(json.dumps(result,ensure_ascii=False))
if __name__=='__main__':main()
