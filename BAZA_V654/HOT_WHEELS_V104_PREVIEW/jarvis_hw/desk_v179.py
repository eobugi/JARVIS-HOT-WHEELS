"""One offline operator entry point. Live actions remain separate, explicitly authorized."""
import argparse,json,sys
from pathlib import Path
from .desk_routes_v175 import route,missing,menu_text,choose,ROUTES
from .m1_preflight_v176 import acceptance_plan,preflight
from .desk_overview_v177 import overview,ERRORS
from .desk_panel_v178 import save
from .monitor_config_v140 import load
from .monitor_operator_v144 import status as alarm_status
from .capture_operator_v149 import status as capture_status,now
from .catalog_search_v170 import search
from .alarm_acceptance_v129 import demo

ROOT=Path(__file__).resolve().parents[2]

def dispatch(key,paths,*,root=ROOT,query=''):
    route(key)
    if missing(key,paths):return {'stan':'brak_sciezek','wymagane':missing(key,paths),'siec':False,'wysylka':False},2
    if key=='m1':return acceptance_plan(),0
    if key=='preflight':
        r=preflight(root);return r,0 if r['pliki_zgodne'] else 2
    if key=='demo':return demo(),0
    if key=='overview':
        r=overview(root,paths);return r,2 if r['pliki_odbioru']['stan']!='zgodne' or any(r[k]['stan'].startswith('blad') for k in ('alarmy','odczyty','katalog')) else 0
    if key=='catalog':
        r=search(paths['repo'],query=query);return r,0 if r['ok'] else 2
    cfg=load(paths['config'])
    if key=='alarms':return alarm_status(cfg,paths['alarm_dir']),0
    r=capture_status(cfg,paths['state_dir'],now());return r,0 if r['spojnosc'] else 2

def interactive(paths,*,root=ROOT,ask=input,show=print):
    show(menu_text())
    try:key=choose(ask('Wybierz jedną opcję: '))
    except (ValueError,EOFError,KeyboardInterrupt):return {'stan':'anulowano_lub_bledna_opcja','siec':False,'wysylka':False},2
    if key is None:return {'stan':'zakonczono','siec':False,'wysylka':False},0
    return dispatch(key,paths,root=root)

def main(argv=None):
    p=argparse.ArgumentParser(description='JARVIS: wspólne menu offline. M1: najpierw fizyczny alarm iPhone, potem eBay DE.')
    p.add_argument('action',choices=['menu','html']+[r.key for r in ROUTES]);p.add_argument('--config');p.add_argument('--state-dir');p.add_argument('--alarm-dir');p.add_argument('--repo');p.add_argument('--query',default='');p.add_argument('--out');p.add_argument('--approve-export',action='store_true');a=p.parse_args(argv);paths={'config':a.config,'state_dir':a.state_dir,'alarm_dir':a.alarm_dir,'repo':a.repo}
    try:
        if a.action=='html':
            if not a.out:raise ValueError('Output required')
            r=overview(ROOT,paths);save(a.out,r,protected=(ROOT,a.state_dir,a.alarm_dir,a.repo,Path(a.config).parent if a.config else None),approved=a.approve_export);result={'stan':'zapisano_html','siec':False,'wysylka':False};code=0
        elif a.action=='menu':result,code=interactive(paths)
        else:result,code=dispatch(a.action,paths,query=a.query)
        print(json.dumps(result,ensure_ascii=True));return code
    except ERRORS:
        print('{"stan":"blad_lokalnych_danych","siec":false,"wysylka":false}');return 1
if __name__=='__main__':raise SystemExit(main())
