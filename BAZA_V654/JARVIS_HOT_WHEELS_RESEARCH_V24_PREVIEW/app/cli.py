"""Local CLI; no network calls, accounts, publishing or buying."""
import argparse,json,sys,sqlite3
from dataclasses import asdict
from pathlib import Path
from .catalog import Catalog,Car
from .identify import review,approve
from .stock import Stock
from .bulk import export_review,export_template
from .monitor import Monitor
from .profit import Costs,evaluate,scenarios
from .search import Lot,collection_links,ebay_url
from .comps import Comparisons,Comp
from .panel import assess,rank
from .report import write_report

def load(p): return json.loads(Path(p).read_text(encoding='utf-8-sig'))
def render(x): print(json.dumps(x,ensure_ascii=False,indent=2,default=str))
def main(argv=None):
    p=argparse.ArgumentParser(description='JARVIS Hot Wheels | lokalny moduł eBay DE')
    p.add_argument('--db',default=str(Path.home()/'.jarvis-ebay'/'catalog.sqlite3'))
    sub=p.add_subparsers(dest='command',required=True)
    for name in ('import-cars','export-cars','import-comps','calculate'):
        q=sub.add_parser(name); q.add_argument('file')
    sub.add_parser('cars')
    q=sub.add_parser('search'); q.add_argument('--query'); q.add_argument('--sold',action='store_true'); q.add_argument('--max-price')
    q=sub.add_parser('comp-template'); q.add_argument('sku');
    q=sub.add_parser('compare'); q.add_argument('sku'); q.add_argument('--as-of',required=True); q.add_argument('--max-age',type=int,default=90); q.add_argument('--synthetic',action='store_true')
    q=sub.add_parser('rank'); q.add_argument('costs'); q.add_argument('lots',nargs='+'); q.add_argument('--as-of',required=True); q.add_argument('--days',type=int,required=True); q.add_argument('--min-sold',type=int,default=3); q.add_argument('--max-age',type=int,default=90); q.add_argument('--buyer-shipping',default='0'); q.add_argument('--synthetic',action='store_true'); q.add_argument('--html')
    for name in ('identify','approve-identification','receive','draft','record-listed','record-sale','adjust-sale','observe-listing'):
        q=sub.add_parser(name); q.add_argument('file')
    sub.add_parser('stock'); sub.add_parser('drafts')
    q=sub.add_parser('bulk-review'); q.add_argument('output'); q.add_argument('skus',nargs='+')
    q=sub.add_parser('bulk-template'); q.add_argument('template'); q.add_argument('config'); q.add_argument('output'); q.add_argument('skus',nargs='+')
    q=sub.add_parser('monitor'); q.add_argument('--as-of',required=True); q.add_argument('--synthetic',action='store_true')
    a=p.parse_args(argv); c=None
    try:
        if a.command=='search':
            if a.sold and not a.query: raise ValueError('--sold wymaga --query')
            render({'url':ebay_url(a.query,a.sold,a.max_price),'warning':'Filtr sprzedaży nie potwierdza ceny końcowej'} if a.query else collection_links(a.max_price)); return 0
        if a.command=='calculate':
            j=load(a.file); costs=Costs(**j['costs']); render(evaluate(costs,j['gross_per_order'],j['days'],'actual') if j.get('kind')=='actual' else scenarios(costs,j['conservative'],j['optimistic'],j['days'])); return 0
        path=Path(a.db).expanduser(); path.parent.mkdir(parents=True,exist_ok=True); c=Catalog(path)
        if a.command=='import-cars': render({'imported':c.import_file(a.file)})
        elif a.command=='export-cars': c.export_file(a.file); render({'exported':len(c.all())})
        elif a.command=='cars': render([asdict(x) for x in c.all()])
        elif a.command=='identify': render(review(c,**load(a.file)))
        elif a.command=='approve-identification':
            j=load(a.file); j['car']=Car(**j['car']); render(asdict(approve(c,**j)))
        elif a.command in ('receive','draft','record-listed','record-sale','adjust-sale','observe-listing','stock','drafts','bulk-review','bulk-template','monitor'):
            stock=Stock(c)
            if a.command=='receive': render(stock.receive(**load(a.file)))
            elif a.command=='draft': render(stock.draft(**load(a.file)))
            elif a.command=='record-listed': stock.record_listed(**load(a.file)); render({'recorded_locally':True})
            elif a.command=='stock': render(stock.all())
            elif a.command=='drafts': render(stock.drafts())
            elif a.command=='bulk-review': render({'exported':export_review(stock,a.skus,a.output)})
            elif a.command=='bulk-template': render(export_template(stock,a.skus,a.template,load(a.config),a.output))
            else:
                m=Monitor(stock)
                if a.command=='record-sale': m.sale(**load(a.file)); render({'recorded_locally':True})
                elif a.command=='adjust-sale': m.adjustment(**load(a.file)); render({'recorded_locally':True})
                elif a.command=='observe-listing': m.observe_listing(**load(a.file)); render({'recorded_locally':True})
                else: render(m.report(a.as_of,a.synthetic))
        else:
            cs=Comparisons(c)
            if a.command=='comp-template':
                car=c.get(a.sku); render({'record_id':'','sku':a.sku,'match_key':car.match_key(),'kind':'active','item_price':'','shipping':'','currency':'EUR','event_date':'','source_url':'','evidence':'manual_listing','source_note':''})
            elif a.command=='import-comps': render({'imported':cs.import_file(a.file)})
            elif a.command=='compare': render(cs.summarize(a.sku,a.as_of,a.max_age,a.synthetic))
            elif a.command=='rank':
                costs=Costs(**load(a.costs)); result=rank([assess(Lot.from_file(f),c,cs,costs,a.as_of,a.days,a.min_sold,a.max_age,a.synthetic,a.buyer_shipping) for f in a.lots])
                if a.html: write_report(result,a.html)
                render(result)
        return 0
    except (ValueError,TypeError,KeyError,OSError,sqlite3.Error) as e:
        print('Błąd: '+str(e),file=sys.stderr); return 2
    finally:
        if c: c.close()
if __name__=='__main__': sys.exit(main())
