"""Compute predictions directly from images; withhold multi-region ambiguity."""
from .scene_v654 import scan


def predict(rows, images, refs):
    out=[]
    for case in rows:
        report=scan(images[case['id']],refs)
        if report.get('photo')!=case['source_sha256']: raise ValueError('prediction source mismatch')
        active=report.get('rows',[])
        deferred=report.get('deferred',[])
        if len(active)==1 and not deferred:
            result=dict(active[0],confirmed=False,valuation_allowed=False)
            status='single_region'
        else:
            result=dict(candidates=[],quality_review_ready=False,confirmed=False,valuation_allowed=False)
            status='no_region' if not active and not deferred else 'ambiguous_regions'
        out.append(dict(id=case['id'],collection_id=case['collection_id'],source_sha256=case['source_sha256'],truth=case['truth'],result=result,prediction_status=status,active_regions=len(active),deferred_regions=len(deferred)))
    return out
