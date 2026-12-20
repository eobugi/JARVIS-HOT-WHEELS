"""Offline collection operator: catalog, report, historical record import and immediate freeze."""
import argparse,os,json,sqlite3
from pathlib import Path
from .analysis_store_v165 import put,register,load
from .analysis_history_v166 import index
from .analysis_index_panel_v168 import render
from .collection_review_v167 import run
from .operator_v159 import read_json
from .monitor_config_v140 import private_dir,load as load_config
from .capture_operator_v149 import now
from .valuation_panel_v163 import render as detail
from .valuation_bundle_v162 import compare
from .transfer import write_new


def write_html(path,content):
    private_dir(Path(path).parent)
    with os.fdopen(os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600),'w',encoding='utf8') as f:f.write(content)

def main(argv=None):
    p=argparse.ArgumentParser(description='JARVIS: katalog kolekcji offline');p.add_argument('--repo',required=True);sub=p.add_subparsers(dest='cmd',required=True)
    for cmd in ('snapshot','bundle'):
        a=sub.add_parser(cmd);a.add_argument('--file',required=True)
    sub.add_parser('list')
    a=sub.add_parser('html');a.add_argument('--out',required=True)
    a=sub.add_parser('detail');a.add_argument('--id',required=True);a.add_argument('--out',required=True)
    a=sub.add_parser('compare');a.add_argument('--id',required=True);a.add_argument('--other',required=True);a.add_argument('--out',required=True)
    a=sub.add_parser('review');a.add_argument('--config',required=True);a.add_argument('--state-dir',required=True);a.add_argument('--lot',required=True)
    a=p.parse_args(argv)
    try:
        private_dir(a.repo)
        if a.cmd=='snapshot':r={'snapshot':put(a.repo,'snapshot',read_json(a.file))}
        elif a.cmd=='bundle':r=register(a.repo,read_json(a.file))
        elif a.cmd=='list':
            r=index(a.repo);print(json.dumps(r,ensure_ascii=False));return 0 if r['ok'] else 2
        elif a.cmd=='html':write_html(a.out,render(a.repo));r={'stan':'zapisano_html'}
        elif a.cmd=='detail':write_html(a.out,detail(load(a.repo,'bundle',a.id)));r={'stan':'zapisano_html'}
        elif a.cmd=='compare':
            private_dir(Path(a.out).parent);write_new(a.out,compare(load(a.repo,'bundle',a.id),load(a.repo,'bundle',a.other)));r={'stan':'zapisano_porownanie'}
        else:
            # Local interactive input; no secrets and no sending capability.
            r=run(load_config(a.config),a.state_dir,a.repo,read_json(a.lot),clock=now,ask=input,show=lambda v:print(json.dumps(v,ensure_ascii=False)))
        print(json.dumps(dict(r,live_actions=False),ensure_ascii=False));return 0
    except (ValueError,TypeError,KeyError,AttributeError,OSError,sqlite3.Error,OverflowError,EOFError,KeyboardInterrupt,RecursionError):
        print('{"stan":"blad_weryfikacji_lub_pliku","live_actions":false}');return 1
if __name__=='__main__':raise SystemExit(main())
