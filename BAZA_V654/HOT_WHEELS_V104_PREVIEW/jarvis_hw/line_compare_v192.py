"""Paired same-image experiment; exact reference coverage only."""
from .crop_metrics_v187 import evaluate
from .workflow import digest
from .transfer import encoded
from .label_enhance_v182 import MODES


def compare(blob,report,baseline,trial,ref):
    for k in ('source_sha256','bundle_sha256','selected_regions'):
        if baseline[k]!=trial[k]:raise ValueError('Different experimental inputs: '+k)
    a=evaluate(blob,report,baseline,ref);b=evaluate(blob,report,trial,ref)
    rows=[]
    for x,y in zip(a['details'],b['details']):
        rows.append(dict(id=x['id'],expected=x['expected'],baseline=x['texts'],trial=y['texts'],baseline_exact=any(x['hits'].values()),trial_exact=any(y['hits'].values())))
    return dict(schema='jarvis-line-compare-v192',baseline_sha256=digest(encoded(baseline)),trial_sha256=digest(encoded(trial)),reference_sha256=a['reference_sha256'],labels=a['labels'],by_mode={m:dict(baseline=a['by_mode'][m],trial=b['by_mode'][m]) for m in MODES},baseline_exact=a['any_mode_exact'],trial_exact=b['any_mode_exact'],gained=sum(not x['baseline_exact'] and x['trial_exact'] for x in rows),lost=sum(x['baseline_exact'] and not x['trial_exact'] for x in rows),rows=rows,kind='development',independence_verified=False,automatic_promotion=False)
