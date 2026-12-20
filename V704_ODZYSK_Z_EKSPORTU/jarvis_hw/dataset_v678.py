"""Small operator summary of a checked report, including absent measurements."""
from .dataset_v677 import checked


def summarize(envelope):
    r=checked(envelope); pre=r['preflight']['report']; ex=r['experiment']
    inner=ex['report'] if ex else None
    metrics=inner['holdout']['overall'] if inner and inner['status']=='experiment_completed' else None
    return dict(status=r['status'],experiment_status=inner['status'] if inner else None,ready=pre['ready'],support_issues=pre['support']['issues'],overlap_review=pre['audit']['review_required'],reference_review=pre['reference_audit']['review_required'],variants_missing_coverage=[v['variant'] for v in r['coverage']['variants'] if v['missing']],holdout=None if metrics is None else {k:metrics[k] for k in ('total','accepted','withheld','accepted_correct','wrong_known','wrong_unknown','precision','coverage','known_recall','unknown_false_accept_rate')},source_sha256=r['runtime']['source_sha256'],manifest_sha256=r['manifest_sha256'],accuracy_verified=False,authenticated=False)
