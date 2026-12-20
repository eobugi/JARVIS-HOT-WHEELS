"""Opt-in local evaluation with variant coverage and reproducible source fingerprint."""
import argparse,json,sys
from .dataset_v672 import load,readiness
from .dataset_v673 import save
from .dataset_v675 import coverage
from .dataset_v676 import fingerprint
from .dataset_v677 import checked
from .dataset_v678 import summarize
from .evaluation_v669 import evaluate
from .evaluation_v668 import seal
from .dataset_v670 import _pairs,_constant


def execute(root,manifest='dataset.json',*,run=False):
    if type(run) is not bool: raise ValueError('invalid run flag')
    runtime=fingerprint(); data=load(root,manifest); pre=readiness(data); cov=coverage(data)
    ex=None; status='preflight_only'
    if run:
        status='blocked'
        if pre['report']['ready']:
            ex=evaluate(*(data[k] for k in ('calibration','holdout','images','refs','thresholds')),**data['policy']); status='experiment_reported'
    if fingerprint()!=runtime: raise ValueError('source or runtime changed during evaluation')
    report=seal(dict(version='V679',manifest_sha256=data['manifest_sha256'],runtime=runtime,coverage=cov,preflight=pre,experiment=ex,status=status,run_requested=run,production_change=False,accuracy_verified=False))
    checked(report); return report


def inspect_file(path):
    with open(path,'rb') as f: raw=f.read(20_000_001)
    if len(raw)>20_000_000: raise ValueError('report byte limit')
    return summarize(json.loads(raw.decode('utf-8'),object_pairs_hook=_pairs,parse_constant=_constant))


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__); sub=p.add_subparsers(dest='command',required=True)
    a=sub.add_parser('evaluate'); a.add_argument('root'); a.add_argument('--manifest',default='dataset.json'); a.add_argument('--run',action='store_true'); a.add_argument('--output')
    b=sub.add_parser('inspect'); b.add_argument('report')
    args=p.parse_args(argv)
    try:
        if args.command=='inspect': result=inspect_file(args.report)
        else:
            report=execute(args.root,args.manifest,run=args.run)
            if args.output: save(report,args.output)
            result=summarize(report) if args.output else report
        print(json.dumps(result,ensure_ascii=False,sort_keys=True,allow_nan=False))
        return 0
    except (OSError,ValueError,TypeError,SyntaxError,KeyError,RecursionError) as e:
        print('Dataset error: '+type(e).__name__,file=sys.stderr); return 2

if __name__=='__main__': raise SystemExit(main())
