"""One-shot local search; no automatic polling or output file."""
import argparse, json, os, sys
from . import browse_live as live

def main(argv=None):
    p=argparse.ArgumentParser(description='JARVIS: aktywne oferty eBay, bez cen sprzedaży. Domyślnie plan bez sieci.')
    p.add_argument('--profile',choices=live.PROFILES,default='all');p.add_argument('--maximum',default='');p.add_argument('--extra',default='');p.add_argument('--limit',type=int,default=25);p.add_argument('--pages',type=int,default=1)
    p.add_argument('--execute',action='store_true');p.add_argument('--environment',choices=['sandbox','production'],default='sandbox');p.add_argument('--approved-use',action='store_true',help='Potwierdzenie uprawnień do konkretnego zastosowania i zgodności z warunkami eBay')
    p.add_argument('--max-unit',default='2.00');p.add_argument('--min-quantity',type=int,default=10)
    a=p.parse_args(argv)
    try:
        requests=live.plan(a.profile,a.maximum,a.extra,a.limit,a.pages)
        live.review({'pages':[],'errors':[],'planned':0,'attempted':0,'all_planned_calls_completed':False},a.max_unit,a.min_quantity)
        if not a.execute:
            out={'network':False,'requests':requests,'estimated_calls':len(requests)}
        else:
            if not a.approved_use:raise ValueError('Brak potwierdzenia uprawnień; nie wysłano zapytań')
            token=os.environ.get('JARVIS_EBAY_APP_TOKEN','')
            if not token:raise ValueError('Brak tokenu aplikacji w środowisku; nie wysłano zapytań')
            out=live.review(live.collect(requests,token=token,environment=a.environment,approved=True),a.max_unit,a.min_quantity)
            out['environment']=a.environment
        print(json.dumps(out,ensure_ascii=False,indent=2));return 1 if out.get('errors') else 0
    except ValueError as e:print(str(e),file=sys.stderr);return 2

if __name__=='__main__':raise SystemExit(main())
