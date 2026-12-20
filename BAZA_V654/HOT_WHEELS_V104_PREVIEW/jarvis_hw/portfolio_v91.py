"""Verified read-only multi-collection dashboard and export."""
import argparse,html,json
from pathlib import Path
from . import portfolio_sources_v87 as sources,portfolio_stock_v88 as stock,portfolio_finance_v89 as finance
from .stock_verify_v72 import verified_files
from .workflow import digest,read_input
from .transfer import write_new,encoded


def build(specs):
    loaded=sources.load(specs)
    return dict(schema='jarvis-portfolio-v91',as_of=loaded[0]['report']['as_of'],portfolio_sha256=sources.binding(loaded),collections=[dict(id=s['id'],lot_id=s['lot_id'],report_sha256=digest(encoded(s['report']))) for s in loaded],stock=stock.view(loaded),finance=finance.consolidate(loaded),orders=[dict(x,collection=s['id']) for s in loaded for x in s['report']['orders']],packages=[dict(x,collection=s['id']) for s in loaded for x in s['report']['packages']],listings=[dict(x,collection=s['id']) for s in loaded for x in s['report']['listings']],sales=[dict(x,collection=s['id']) for s in loaded for x in s['report']['sales']],cancellations=[dict(x,collection=s['id']) for s in loaded for x in s['report']['cancellations']],production_imported=False,remote_actions=False,source_verified=False,warning='Ręcznie zadeklarowane dane, tylko lokalny odczyt. Bez weryfikacji bankowej i podatkowej.')


def render(r):
    esc=lambda x:html.escape(str(x),quote=True)
    def table(title,rows,keys):
        return '<section><h2>'+esc(title)+'</h2><table><thead><tr>'+''.join('<th>'+esc(v)+'</th>' for k,v in keys)+'</tr></thead><tbody>'+''.join('<tr>'+''.join('<td>'+esc(x.get(k,''))+'</td>' for k,v in keys)+'</tr>' for x in rows)+'</tbody></table></section>'
    stockkeys=[('collection','Kolekcja'),('sku','SKU'),('name','Model'),('location','Półka'),('status','Stan')]
    return ('<!doctype html><html lang="pl"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'"><title>JARVIS V91</title><style>body{font:16px system-ui;max-width:1100px;margin:auto;padding:1rem;background:#f8fafc;color:#182432}section{overflow:auto;background:white;margin:1rem 0;padding:1rem;border:1px solid #d5dce5;border-radius:8px}table{border-collapse:collapse;width:100%}td,th{text-align:left;padding:.6rem;border-bottom:1px solid #ddd}</style><h1>JARVIS | Wszystkie kolekcje</h1><p>Stan na '+esc(r['as_of'])+'</p><p>Zysk przed podatkiem: '+esc(r['finance']['recorded_profit_before_tax_eur'])+' EUR. Koszt pozostałego magazynu: '+esc(r['finance']['remaining_inventory_cost_eur'])+' EUR.</p>'
      +table('Kolekcje',r['finance']['collections'],[('collection','Kolekcja'),('profit_eur','Zysk EUR'),('remaining_cost_eur','Magazyn EUR'),('purchases_eur','Zakupy EUR')])
      +table('Magazyn',r['stock']['active'],stockkeys)+table('Do wysyłki',r['stock']['pick_queue'],stockkeys)+table('Wstrzymane',r['stock']['holds'],stockkeys)
      +table('Zamówienia',r['orders'],[('collection','Kolekcja'),('order_id','Zamówienie'),('on','Data'),('lines','Pozycje')])+table('Paczki',r['packages'],[('collection','Kolekcja'),('package_id','Paczka'),('order_id','Zamówienie'),('on','Data')])
      +table('Oferty',r['listings'],[('collection','Kolekcja'),('sku','SKU'),('listing_id','ID eBay')])+table('Sprzedaż i zwroty',r['sales'],[('collection','Kolekcja'),('sku','SKU'),('gross_eur','Wpływy EUR'),('refund_eur','Zwroty EUR'),('profit_eur','Wynik EUR'),('returned_sku','Przywrócone SKU')])+table('Anulowania',r['cancellations'],[('collection','Kolekcja'),('line_id','Pozycja'),('new_sku','Nowe SKU'),('on','Data')])+table('Miesiące',r['finance']['monthly'],[('month','Miesiąc'),('gross_eur','Wpływy EUR'),('result_eur','Zysk EUR'),('purchases_eur','Zakupy EUR'),('partial_coverage','Niepełne pokrycie')])+'<p>'+esc(r['warning'])+'</p></html>')


def export(specs,out):
    r=build(specs);folder=Path(out);folder.mkdir(mode=0o700)
    write_new(folder/'report.json',r)
    with (folder/'report.html').open('x',encoding='utf-8') as f:f.write(render(r))
    write_new(folder/'manifest.json',{n:digest((folder/n).read_bytes()) for n in ('report.json','report.html')})
    return r


def verify_export(specs,folder):
    data,_=verified_files(folder,('report.json','report.html'));r=build(specs)
    if json.loads(data['report.json'])!=r or data['report.html']!=render(r).encode():raise ValueError('Portfolio report does not match replay')
    return r


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('sources');p.add_argument('--out',required=True);p.add_argument('--verify',action='store_true');a=p.parse_args();specs=json.loads(read_input(a.sources));r=verify_export(specs,a.out) if a.verify else export(specs,a.out);print(json.dumps(r,ensure_ascii=False))
if __name__=='__main__':main()
