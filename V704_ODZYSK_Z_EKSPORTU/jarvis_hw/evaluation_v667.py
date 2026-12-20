"""Descriptive sensitivity to removal of an entire declared collection."""
from .calibration_v595 import evaluate


def sensitivity(cases,threshold):
    cases=list(cases); baseline=evaluate(cases,threshold)
    groups=sorted({c['collection_id'] for c in cases}); rows=[]
    for group in groups:
        left=[c for c in cases if c['collection_id']!=group]
        if left: rows.append(dict(removed_collection=group,metrics=evaluate(left,threshold)))
    spans={}
    for key in ('precision','coverage','known_recall','unknown_false_accept_rate'):
        values=[r['metrics'][key] for r in rows if r['metrics'][key] is not None]
        spans[key]=dict(minimum=min(values) if values else None,maximum=max(values) if values else None,eligible=len(values))
    return dict(baseline=baseline,rows=rows,ranges=spans,collection_count=len(groups),interpretation='descriptive sensitivity; not a confidence interval',independence_verified=False)
