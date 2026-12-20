"""Local command line: new outputs only, no database, no network."""
import argparse,json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from verify_release import verify
from app.profit import Costs
from preview_v18 import workflow as w

def get(path):return w.load(w.read(path,8_000_000),8_000_000)
def main():
    p=argparse.ArgumentParser(description='JARVIS V18 PREVIEW | Kolekcja przed zakupem');s=p.add_subparsers(dest='cmd',required=True)
    a=s.add_parser('intake');a.add_argument('folders',nargs='+');a.add_argument('--quantity',type=int,required=True)
    for name in ('variants','queue','research','report','valuation','forecast'):
        a=s.add_parser(name);a.add_argument('lot');a.add_argument('--sources',nargs='+',required=True)
        if name in ('research','report'):a.add_argument('sku');a.add_argument('raw')
        if name=='report':a.add_argument('--selected',nargs='+',required=True);a.add_argument('--confirmed',action='store_true')
        if name in ('valuation','forecast'):a.add_argument('--reports',nargs='*',default=[]);a.add_argument('--as-of',required=True)
        if name=='forecast':a.add_argument('--costs',required=True);a.add_argument('--days',type=int,required=True);a.add_argument('--sell-percent',required=True);a.add_argument('--discount-percent',required=True)
    for a in s.choices.values():a.add_argument('--out',required=True,type=Path)
    args=p.parse_args();verify(ROOT);c=args.cmd
    if c=='intake':r=w.intake(args.folders,args.quantity)
    else:
        lot=get(args.lot);w.verify_sources(lot,args.sources)
        if c=='variants':r=w.variant_options(lot)
        elif c=='queue':r=w.queue(lot)
        elif c=='research':r=w.research(lot,args.sku,w.read(args.raw,400000).decode('utf-8-sig'))
        elif c=='report':r=w.report(lot,args.sku,w.read(args.raw,400000).decode('utf-8-sig'),args.selected,args.confirmed)
        elif c=='valuation':r=w.valuation(lot,[get(p) for p in args.reports],args.as_of)
        else:r=w.forecast(lot,[get(p) for p in args.reports],args.as_of,Costs(**get(args.costs)),args.days,args.sell_percent,args.discount_percent)
    result=json.dumps(r,ensure_ascii=False,indent=2,default=str)+'\n'
    with args.out.open('x',encoding='utf-8') as f:f.write(result)
    print('Zapisano:',args.out)
if __name__=='__main__':
    try:main()
    except (ValueError,OSError,RuntimeError,TypeError,KeyError) as e:print('Błąd:',e,file=sys.stderr);sys.exit(2)
