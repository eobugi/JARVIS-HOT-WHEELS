"""Local CLI for frozen valuations, replay and static Polish reports. No remote actions."""
import argparse,json,os,sqlite3
from pathlib import Path
from .operator_v159 import read_json
from .monitor_config_v140 import load,private_dir
from .capture_operator_v149 import now
from .transfer import write_new
from .valuation_snapshot_v160 import freeze
from .valuation_bundle_v162 import build,verify,compare
from .valuation_panel_v163 import render
from .auction_watch_v119 import timestamp

def main(argv=None):
    p=argparse.ArgumentParser(description='JARVIS: historyczna wycena offline');subs=p.add_subparsers(dest='cmd',required=True)
    a=subs.add_parser('freeze');a.add_argument('--config',required=True);a.add_argument('--state-dir',required=True);a.add_argument('--review',required=True);a.add_argument('--lot',required=True);a.add_argument('--lot-confirmed',action='store_true');a.add_argument('--out',required=True)
    a=subs.add_parser('analyze');a.add_argument('--snapshot',required=True);a.add_argument('--decision',action='append',default=[]);a.add_argument('--as-of',required=True);a.add_argument('--costs',required=True);a.add_argument('--scenarios',required=True);a.add_argument('--out',required=True)
    for cmd in ('verify','html','compare'):
        a=subs.add_parser(cmd);a.add_argument('--bundle',required=True)
        if cmd=='compare':a.add_argument('--other',required=True)
        if cmd!='verify':a.add_argument('--out',required=True)
    a=p.parse_args(argv)
    try:
        if a.cmd=='verify':verify(read_json(a.bundle));print('{"stan":"zgodny_historyczny","wysylka":false}');return 0
        private_dir(Path(a.out).parent)
        if a.cmd=='freeze':r=freeze(load(a.config),a.state_dir,read_json(a.review),read_json(a.lot),now(),lot_confirmed=a.lot_confirmed)
        elif a.cmd=='analyze':
            if a.as_of>timestamp(now()).date().isoformat():raise ValueError('Future analysis date')
            r=build(read_json(a.snapshot),[read_json(x) for x in a.decision],a.as_of,read_json(a.costs),read_json(a.scenarios))
        elif a.cmd=='compare':r=compare(read_json(a.bundle),read_json(a.other))
        else:
            h=render(read_json(a.bundle));fd=os.open(a.out,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
            with os.fdopen(fd,'w',encoding='utf8') as f:f.write(h)
            print('{"stan":"zapisano_html","wysylka":false}');return 0
        write_new(a.out,r);print('{"stan":"zapisano","wysylka":false}');return 0
    except (ValueError,TypeError,KeyError,AttributeError,OSError,sqlite3.Error,OverflowError):
        print('{"stan":"blad_weryfikacji_lub_pliku","wysylka":false}');return 1
if __name__=='__main__':raise SystemExit(main())
