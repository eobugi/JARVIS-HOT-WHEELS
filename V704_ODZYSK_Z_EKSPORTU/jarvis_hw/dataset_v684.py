"""Compare completed V679 reports offline; never run recognition or choose a threshold."""
import argparse,json,sys
from .dataset_v670 import _pairs,_constant
from .dataset_v681 import compatible
from .dataset_v682 import transitions
from .dataset_v683 import changes
from .dataset_v673 import save
from .evaluation_v668 import seal


def compare(before,after):
    a,b,x,y,left,right=compatible(before,after)
    old=x['decision_ledger']['overall']; new=y['decision_ledger']['overall']
    return seal(dict(version='V684',manifest_sha256=a['manifest_sha256'],protocol_sha256=x['trial_spec']['sha256'],before_sha256=before['sha256'],after_sha256=after['sha256'],source_before=a['runtime']['source_sha256'],source_after=b['runtime']['source_sha256'],threshold_before=old['threshold'],threshold_after=new['threshold'],paired=transitions(left,right),changes=changes(left,right,old,new),recognition_executed=False,production_change=False,accuracy_verified=False,independence_verified=False,selection_allowed=False))


def read(path):
    with open(path,'rb') as f: raw=f.read(20_000_001)
    if len(raw)>20_000_000: raise ValueError('report byte limit')
    return json.loads(raw.decode('utf-8'),object_pairs_hook=_pairs,parse_constant=_constant)


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('before'); p.add_argument('after'); p.add_argument('--output'); args=p.parse_args(argv)
    try:
        result=compare(read(args.before),read(args.after))
        if args.output: save(result,args.output)
        print(json.dumps(result,ensure_ascii=False,allow_nan=False,sort_keys=True)); return 0
    except (OSError,ValueError,TypeError,KeyError,AttributeError,RecursionError) as e:
        print('Comparison error: '+type(e).__name__,file=sys.stderr); return 2

if __name__=='__main__': raise SystemExit(main())
