"""Check report nesting, linkage and critical safety flags; not authentication."""
from .evaluation_v668 import verify


def checked(envelope):
    def require(condition):
        if not condition: raise ValueError('invalid report structure or linkage')
    def unwrap(e,version):
        require(isinstance(e,dict) and set(e)=={'report','sha256','authenticated'} and verify(e))
        r=e['report']; require(isinstance(r,dict) and r.get('version')==version)
        return r
    r=unwrap(envelope,'V679')
    require(r.get('production_change') is False and r.get('accuracy_verified') is False)
    pre=unwrap(r.get('preflight'),'V672')
    require(pre.get('production_change') is False and pre.get('accuracy_verified') is False and pre.get('recognition_executed') is False)
    require(pre.get('manifest_sha256')==r.get('manifest_sha256') and type(pre.get('ready')) is bool)
    require(type(r.get('run_requested')) is bool)
    experiment=r.get('experiment')
    if experiment is None:
        require(r.get('status')==('blocked' if r['run_requested'] and not pre['ready'] else 'preflight_only') and not (r['run_requested'] and pre['ready']))
    else:
        require(r['run_requested'] and pre['ready'] and r.get('status')=='experiment_reported')
        ex=unwrap(experiment,'V669'); unwrap(ex.get('trial_spec'),'V669')
        require(ex.get('production_change') is False and ex.get('accuracy_verified') is False and ex.get('calibrated') is False)
        require(ex.get('status') in ('no_threshold','experiment_completed','overlap_review_required','reference_review_required','insufficient_support'))
        if ex['status']=='experiment_completed':
            require(isinstance(ex.get('calibration'),dict) and isinstance(ex['calibration'].get('selected'),dict))
            require(isinstance(ex.get('decision_ledger'),dict) and isinstance(ex.get('holdout'),dict))
            threshold=ex['calibration']['selected'].get('threshold')
            require(threshold is not None and threshold==ex['decision_ledger'].get('threshold')==ex['holdout'].get('overall',{}).get('threshold'))
            require(ex['decision_ledger'].get('overall')==ex['holdout'].get('overall'))
        else:
            require(ex.get('holdout') is None and ex.get('decision_ledger') is None)
    return r
