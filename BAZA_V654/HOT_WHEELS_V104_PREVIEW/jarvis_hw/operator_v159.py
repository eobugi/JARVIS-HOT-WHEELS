"""Polish local CLI: review saved auction, stage sale evidence, research gaps, valuation."""
import argparse,json,os,sqlite3,warnings,getpass
from pathlib import Path
from .monitor_config_v140 import load,unique,private_dir
from .workflow import read_input
from .transfer import write_new
from .capture_operator_v149 import now
from .capture_review_v155 import session
from .sales_provenance_v156 import prepare,approval_code
from .research_queue_v157 import queue
from .valuation_operator_v158 import report


def read_json(path):return json.loads(read_input(path),object_pairs_hook=unique)

def inputs(a):
    if a.inputs and a.decision:raise ValueError('Choose one input method')
    return read_json(a.inputs) if a.inputs else [read_json(p) for p in a.decision]

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='cmd',required=True)
    a=sub.add_parser('review');a.add_argument('--config',required=True);a.add_argument('--state-dir',required=True);a.add_argument('--alarm-dir');a.add_argument('--allow-test-push',action='store_true');a.add_argument('--approval-out');a.add_argument('--valuation-only',action='store_true')
    a=sub.add_parser('stage');a.add_argument('--lot',required=True);a.add_argument('--csv',required=True);a.add_argument('--source',required=True);a.add_argument('--as-of',required=True);a.add_argument('--captured-at',required=True);a.add_argument('--reviewed-source',action='store_true');a.add_argument('--out',required=True)
    a=sub.add_parser('decision');a.add_argument('--lot',required=True);a.add_argument('--envelope',required=True);a.add_argument('--id',action='append',required=True);a.add_argument('--confirmation');a.add_argument('--out')
    a=sub.add_parser('research');a.add_argument('--lot',required=True);a.add_argument('--inputs');a.add_argument('--decision',action='append',default=[]);a.add_argument('--as-of',required=True);a.add_argument('--out',required=True)
    a=sub.add_parser('valuation');a.add_argument('--config',required=True);a.add_argument('--state-dir',required=True);a.add_argument('--approval',required=True);a.add_argument('--lot',required=True);a.add_argument('--inputs');a.add_argument('--decision',action='append',default=[]);a.add_argument('--costs',required=True);a.add_argument('--scenarios',required=True);a.add_argument('--lot-confirmed',action='store_true');a.add_argument('--out',required=True)
    a=p.parse_args(argv)
    try:
        if a.cmd=='review':
            cfg=load(a.config);env=dict(os.environ);transport=None
            if a.valuation_only and a.allow_test_push:raise ValueError('Choose valuation or test push')
            if a.allow_test_push:
                if not a.alarm_dir:raise ValueError('Private alarm directory required')
                private_dir(a.alarm_dir)
                from .pushover_v127 import send
                transport=send
            with open('/dev/tty','r',encoding='utf8') as inp,open('/dev/tty','w',encoding='utf8') as tty,warnings.catch_warnings():
                warnings.simplefilter('error',getpass.GetPassWarning)
                def ask(q):
                    tty.write(q);tty.flush();s=inp.readline()
                    if not s:raise EOFError()
                    return s.strip()
                def show(x):tty.write(json.dumps(x,ensure_ascii=True,indent=2)+'\n');tty.flush()
                if a.allow_test_push:
                    for k in ('JARVIS_PUSHOVER_TOKEN','JARVIS_PUSHOVER_USER','JARVIS_PUSHOVER_DEVICE'):
                        if not env.get(k):env[k]=getpass.getpass(k+': ')
                def save(approval):
                    private_dir(Path(a.approval_out).parent);write_new(a.approval_out,approval)
                r=session(cfg,a.state_dir,a.alarm_dir,clock=now,ask=ask,show=show,transport=transport,env=env,allow_send=a.allow_test_push,save_approval=save if a.approval_out else None,valuation_only=a.valuation_only)
            print(json.dumps(r));return 0 if r['state'] in ('cancelled','preview_only','accepted') else 1
        lot=read_json(a.lot)
        if a.cmd=='stage':r=prepare(lot,read_input(a.csv),a.as_of,a.source,a.captured_at,reviewed=a.reviewed_source)
        elif a.cmd=='decision':
            e=read_json(a.envelope);code=approval_code(lot,e,a.id)
            if a.confirmation is None:
                print(json.dumps({'kod':'ACCEPT '+code,'zapisano':False}));return 0
            if a.confirmation!='ACCEPT '+code or not a.out:raise ValueError('Exact confirmation and output required')
            r={'envelope':e,'accepted':a.id,'confirmation':a.confirmation}
        elif a.cmd=='research':r=queue(lot,inputs(a),a.as_of)
        else:r=report(load(a.config),a.state_dir,read_json(a.approval),lot,inputs(a),now(),read_json(a.costs),read_json(a.scenarios),lot_confirmed=a.lot_confirmed)
        private_dir(Path(a.out).parent);write_new(a.out,r);print(json.dumps({'stan':'zapisano','wysylka':False}));return 0
    except (ValueError,TypeError,KeyError,AttributeError,OSError,EOFError,sqlite3.Error,getpass.GetPassWarning):
        print('{"stan":"blad_lokalny_lub_weryfikacji","wysylka":"niepotwierdzona"}');return 1
if __name__=='__main__':raise SystemExit(main())
