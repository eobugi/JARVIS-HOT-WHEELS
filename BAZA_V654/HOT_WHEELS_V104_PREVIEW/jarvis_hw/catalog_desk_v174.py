"""Polish offline catalog desk with search, CSV export and external integrity baseline."""
import argparse,json,os
from pathlib import Path
from .catalog_search_v170 import search
from .catalog_export_v171 import export
from .catalog_inventory_v172 import seal,audit
from .catalog_panel_v173 import render
from .collection_operator_v169 import write_html
from .operator_v159 import read_json


def main(argv=None):
    p=argparse.ArgumentParser(description='JARVIS: przegląd i kontrola katalogu offline');p.add_argument('--repo',required=True);sub=p.add_subparsers(dest='cmd',required=True)
    for cmd in ('search','csv','html'):
        a=sub.add_parser(cmd);a.add_argument('--query',default='');a.add_argument('--mode',choices=['fixture','authorized_read']);a.add_argument('--min-quantity',type=int);a.add_argument('--max-total-cents',type=int);a.add_argument('--coverage',choices=['all','none','partial','complete'],default='all');a.add_argument('--since');a.add_argument('--until');a.add_argument('--order',choices=['newest','oldest','cost'],default='newest')
        if cmd!='search':a.add_argument('--out',required=True)
        if cmd=='csv':a.add_argument('--approve-export',action='store_true')
    a=sub.add_parser('seal');a.add_argument('--out',required=True);a.add_argument('--approve',action='store_true')
    a=sub.add_parser('audit');a.add_argument('--reference',required=True)
    a=p.parse_args(argv);params=vars(a).copy();repo=params.pop('repo');cmd=params.pop('cmd');out=params.pop('out',None)
    try:
        if out is not None and Path(out).parent.resolve()==Path(repo).resolve():raise ValueError('Output inside store')
        if cmd=='search':r=search(repo,**params)
        elif cmd=='csv':r=export(repo,out,consent=params.pop('approve_export'),**params)
        elif cmd=='html':write_html(out,render(repo,**params));r={'stan':'zapisano_html','live_actions':False}
        elif cmd=='seal':r=seal(repo,out,approved=params['approve'])
        else:r=audit(repo,read_json(params['reference']))
        print(json.dumps(r,ensure_ascii=False));return 0 if r.get('ok',True) else 2
    except (ValueError,TypeError,KeyError,AttributeError,OSError,OverflowError,RecursionError):
        print('{"stan":"blad_weryfikacji_lub_pliku","live_actions":false}');return 1
if __name__=='__main__':raise SystemExit(main())
