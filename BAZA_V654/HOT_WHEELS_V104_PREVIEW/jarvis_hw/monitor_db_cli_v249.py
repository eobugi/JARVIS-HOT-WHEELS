"""Local forensic evidence sealing and verification; never repairs or starts a monitor."""
import argparse,json,sqlite3,zipfile
from .monitor_config_v140 import load
from .monitor_db_archive_v248 import seal,verify

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--config',required=True)
    sub=p.add_subparsers(dest='action',required=True)
    a=sub.add_parser('seal');a.add_argument('--state-dir',required=True);a.add_argument('--destination',required=True);a.add_argument('--expected',required=True);a.add_argument('--writers-stopped',action='store_true');a.add_argument('--confirm',required=True)
    a=sub.add_parser('verify');a.add_argument('--archive',required=True);a.add_argument('--expected',required=True)
    args=p.parse_args(argv)
    try:
        cfg=load(args.config)
        if args.action=='seal':r=seal(cfg,args.state_dir,args.destination,args.expected,quiescent=args.writers_stopped,confirmed=args.confirm=='SEAL '+args.expected)
        else:r=dict(verify(cfg,args.archive,args.expected),state='verified')
        print(json.dumps(r,sort_keys=True));return 0
    except (ValueError,OSError,TypeError,KeyError,AttributeError,sqlite3.Error,zipfile.BadZipFile,RuntimeError,OverflowError,UnicodeError):
        print('{"state":"local_error","details_omitted":true,"resume_allowed":false,"network":false,"push":false}');return 2
if __name__=='__main__':raise SystemExit(main())
