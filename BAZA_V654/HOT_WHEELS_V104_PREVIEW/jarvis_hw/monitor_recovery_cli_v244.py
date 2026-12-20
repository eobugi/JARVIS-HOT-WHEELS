"""Local monitor diagnosis and explicit preservation/stop. No provider transport or secrets."""
import argparse,json,sqlite3
from datetime import datetime,timezone
from .monitor_config_v140 import load
from .monitor_recovery_plan_v241 import plan
from .monitor_recovery_archive_v242 import archive
from .monitor_recovery_stop_v243 import stop_checked

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--config',required=True);p.add_argument('--state-dir',required=True)
    sub=p.add_subparsers(dest='action',required=True);sub.add_parser('status');a=sub.add_parser('archive');a.add_argument('--destination',required=True);a.add_argument('--expected',required=True);a=sub.add_parser('stop');a.add_argument('--expected',required=True);a.add_argument('--confirm',required=True)
    args=p.parse_args(argv)
    try:
        cfg=load(args.config)
        if args.action=='status':
            r=plan(cfg,args.state_dir,datetime.now(timezone.utc).isoformat(timespec='seconds'));code=int(r['snapshot']['state'] not in ('healthy','complete','stopped'))
        elif args.action=='archive':r=dict(state=archive(cfg,args.state_dir,args.destination,args.expected),network=False,push=False);code=0
        else:r=stop_checked(cfg,args.state_dir,args.expected,args.confirm);code=0
        print(json.dumps(r,sort_keys=True,ensure_ascii=True));return code
    except (OSError,ValueError,TypeError,KeyError,sqlite3.Error,OverflowError):
        print('{"state":"local_error","details_omitted":true,"network":false,"push":false}');return 2
if __name__=='__main__':raise SystemExit(main())
