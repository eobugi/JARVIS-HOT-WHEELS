"""Offline reference intake CLI; writes only new reports, never a production bank."""
import argparse,json,sys
from hashlib import sha256
from .dataset_v670 import parse
from .dataset_v671 import read_local
from .dataset_v684 import read
from .dataset_v690 import confusion
from .dataset_v691 import priorities
from .dataset_v692 import prepare
from .dataset_v693 import stage
from .dataset_v673 import save
from .evaluation_v668 import seal


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__); sub=p.add_subparsers(dest='command',required=True)
    c=sub.add_parser('confusion'); c.add_argument('before'); c.add_argument('after'); c.add_argument('comparison')
    for name in ('priorities','prepare','stage'):
        a=sub.add_parser(name); a.add_argument('root'); a.add_argument('input'); a.add_argument('--manifest',default='dataset.json')
        if name=='stage': a.add_argument('answers')
    for a in sub.choices.values(): a.add_argument('--output')
    args=p.parse_args(argv)
    try:
        if args.command=='confusion': result=confusion(*(read(x) for x in (args.before,args.after,args.comparison)))
        else:
            raw=read_local(args.root,args.manifest,1_000_000); spec=parse(raw); digest=sha256(raw).hexdigest(); values=read(args.input)
            if args.command=='priorities': result=seal(dict(version='V691',manifest_sha256=digest,priorities=priorities(spec,values),catalog_independence_verified=False,production_change=False))
            elif args.command=='prepare': result=prepare(args.root,spec,digest,values)
            else: result=stage(args.root,args.manifest,values,read(args.answers))
        if args.output: save(result,args.output)
        print(json.dumps(result,ensure_ascii=False,allow_nan=False,sort_keys=True)); return 0
    except (OSError,ValueError,TypeError,KeyError,AttributeError,RecursionError) as e:
        print('Intake error: '+type(e).__name__,file=sys.stderr); return 2

if __name__=='__main__': raise SystemExit(main())
