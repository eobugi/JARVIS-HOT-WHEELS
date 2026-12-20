"""Opt-in experimental evaluation with reference audit and reviewable report."""
from .evaluation_v656 import prepare
from .evaluation_v657 import labels
from .evaluation_v658 import predict
from .evaluation_v660 import audit
from .evaluation_v661 import support
from .evaluation_v662 import freeze
from .evaluation_v663 import by_collection
from .evaluation_v665 import audit_references
from .evaluation_v666 import decisions
from .evaluation_v667 import sensitivity
from .evaluation_v668 import seal
from .calibration_v600 import select_threshold,error_summary
from .calibration_v595 import score


def evaluate(calibration,holdout,images,refs,thresholds,*,min_cases_per_class=2,min_collections_per_class=2,min_precision=.95,max_unknown_false_accept=.05,min_accepted=1,distance=4,max_comparisons=1_000_000):
    if not score(min_precision) or not score(max_unknown_false_accept) or type(min_accepted) is not int or min_accepted<1: raise ValueError('invalid threshold policy')
    a,b,refs=prepare(calibration,holdout,images,refs); labels(a+b,refs)
    settings=dict(min_cases_per_class=min_cases_per_class,min_collections_per_class=min_collections_per_class,min_precision=min_precision,max_unknown_false_accept=max_unknown_false_accept,min_accepted=min_accepted,distance=distance,max_comparisons=max_comparisons)
    spec=freeze(a,b,refs,thresholds,settings)
    spec=seal(dict(spec['specification'],version='V669'))
    readiness=support(a,b,min_cases_per_class=min_cases_per_class,min_collections_per_class=min_collections_per_class)
    n=len(a)+len(b); pairs=n*(n-1)//2+n*len(refs)+len(refs)*(len(refs)-1)//2
    if type(max_comparisons) is not int or not 1<=max_comparisons<=1_000_000 or pairs*144>max_comparisons: raise ValueError('combined comparison limit')
    overlap=audit(a,b,images,refs,distance=distance,max_comparisons=max_comparisons)
    bank=audit_references(refs,distance=distance,max_comparisons=max_comparisons)
    result=dict(version='V669',trial_spec=spec,support=readiness,audit=overlap,reference_audit=bank,calibration=None,holdout=None,holdout_errors=None,decision_ledger=None,sensitivity=None,calibrated=False,accuracy_verified=False,independence_verified=False,production_change=False)
    if overlap['review_required']: return seal(dict(result,status='overlap_review_required'))
    if bank['review_required']: return seal(dict(result,status='reference_review_required'))
    if not readiness['ready']: return seal(dict(result,status='insufficient_support'))
    left=predict(a,images,refs)
    choice=select_threshold(left,spec['report']['thresholds'],min_precision=min_precision,max_unknown_false_accept=max_unknown_false_accept,min_accepted=min_accepted)
    result['calibration']=choice
    if choice['selected'] is None: return seal(dict(result,status='no_threshold'))
    threshold=choice['selected']['threshold']; right=predict(b,images,refs)
    result.update(status='experiment_completed',holdout=by_collection(right,threshold),holdout_errors=error_summary(right,threshold),decision_ledger=decisions(right,threshold),sensitivity=sensitivity(right,threshold))
    return seal(result)
