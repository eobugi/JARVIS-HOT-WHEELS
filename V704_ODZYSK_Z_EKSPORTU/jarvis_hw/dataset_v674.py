"""Explicit local experimental CLI. Default checks readiness only; no network."""
import argparse,json,sys
from .dataset_v672 import load,readiness
from .dataset_v673 import save
from .evaluation_v669 import evaluate
from .evaluation_v668 import seal


def execute(root,manifest='dataset.json',*,run=False):
    data=load(root,manifest); pre=readiness(data)
    if not run or not pre['report']['ready']:
        return pre
    result=evaluate(*(data[k] for k in ('calibration','holdout','images','refs','thresholds')),**data['policy'])
    return seal(dict(version='V674',manifest_sha256=data['manifest_sha256'],preflight=pre,experiment=result,production_change=False,accuracy_verified=False))


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root'); parser.add_argument('--manifest',default='dataset.json'); parser.add_argument('--run',action='store_true'); parser.add_argument('--output')
    args=parser.parse_args(argv)
    try:
        report=execute(args.root,args.manifest,run=args.run)
        if args.output: save(report,args.output)
        else: print(json.dumps(report,ensure_ascii=False,sort_keys=True,allow_nan=False))
    except (OSError,ValueError,TypeError,SyntaxError) as e:
        print('Dataset error: '+type(e).__name__,file=sys.stderr); return 2
    return 0

if __name__=='__main__': raise SystemExit(main())
