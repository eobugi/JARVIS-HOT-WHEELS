"""Offline audit of a saved comparison with its two original reports."""
import argparse,json,sys
from .dataset_v684 import read
from .dataset_v685 import replay
from .dataset_v681 import compatible
from .dataset_v686 import differences
from .dataset_v687 import review
from .dataset_v688 import summarize
from .dataset_v673 import save
from .evaluation_v668 import seal


def audit(before,after,comparison):
    checked=replay(before,after,comparison)
    a,b,x,y,left,right=compatible(before,after)
    queue=review(left,right)
    return seal(dict(version='V689',comparison_sha256=checked['sha256'],before_sha256=before['sha256'],after_sha256=after['sha256'],manifest_sha256=a['manifest_sha256'],provenance=differences(a['runtime'],b['runtime']),threshold_changed=x['decision_ledger']['threshold']!=y['decision_ledger']['threshold'],review=queue,summary=summarize(queue,len(left)),comparison_replayed=True,recognition_executed=False,production_change=False,accuracy_verified=False,selection_allowed=False))


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('before'); p.add_argument('after'); p.add_argument('comparison'); p.add_argument('--output'); args=p.parse_args(argv)
    try:
        result=audit(*(read(p) for p in (args.before,args.after,args.comparison)))
        if args.output: save(result,args.output)
        print(json.dumps(result,ensure_ascii=False,allow_nan=False,sort_keys=True)); return 0
    except (OSError,ValueError,TypeError,KeyError,AttributeError,RecursionError) as e:
        print('Audit error: '+type(e).__name__,file=sys.stderr); return 2

if __name__=='__main__': raise SystemExit(main())
