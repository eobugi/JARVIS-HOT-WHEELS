"""Opt-in offline evaluation: actual scans, split checks, no production changes."""
from .evaluation_v656 import prepare
from .evaluation_v657 import labels
from .evaluation_v658 import predict
from .calibration_v610 import audit_transforms
from .calibration_v605 import uncertainty


def evaluate(calibration, holdout, images, refs, thresholds, **policy):
    a,b,refs=prepare(calibration,holdout,images,refs)
    labels(a+b,refs)
    audit=audit_transforms(a,b,images)
    base=dict(audit=audit,calibrated=False,accuracy_verified=False,production_change=False,independence_verified=False)
    if audit['review_required']:
        return dict(base,trial=None,predictions=None,holdout_uncertainty=None)
    left=predict(a,images,refs)
    # Holdout scanning is deferred until a calibration threshold is selected.
    from .calibration_v600 import select_threshold
    choice=select_threshold(left,thresholds,**policy)
    if choice['selected'] is None:
        return dict(base,trial=dict(calibration=choice,holdout=None),predictions=dict(calibration=left,holdout=None),holdout_uncertainty=None)
    right=predict(b,images,refs)
    # Reuse the same frozen calibration policy, without consuming a generator twice.
    threshold=choice['selected']['threshold']
    from .calibration_v595 import evaluate as metrics
    from .calibration_v600 import error_summary
    validation=metrics(right,threshold)
    trial=dict(calibration=choice,holdout=validation,holdout_errors=error_summary(right,threshold),calibrated=False,production_change=False)
    return dict(base,trial=trial,predictions=dict(calibration=left,holdout=right),holdout_uncertainty=uncertainty(validation))
