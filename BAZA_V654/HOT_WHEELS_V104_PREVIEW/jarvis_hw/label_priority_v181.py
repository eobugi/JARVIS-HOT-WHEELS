"""Rank unresolved text regions for review without changing OCR candidates."""
from .label_quality_v180 import audit,rect
from .geometry import iou
from .workflow import digest
from .transfer import encoded
from .evidence import FLAGS


def plan(blob, report, limit=24):
    if type(limit) is not int or not 1<=limit<=48:raise ValueError('Invalid limit')
    q=audit(blob,report);rows=[];skipped=[];chosen=[]
    for r in q['rows']:
        if r['status']=='manual_review':
            skipped.append(dict(id=r['id'],reason='existing_review_candidate'));continue
        # All unresolved kinds remain eligible; do not suppress unknown text on quality alone.
        priority={'no_candidate':0,'scope_review':1,'ambiguous':1,'weak_evidence':2}.get(r['status'],3)
        rows.append((priority,len(r['quality']['flags']),r['id'],r))
    for _,_,_,r in sorted(rows):
        coords=rect(r['box'],report['width'],report['height'],.45)
        b=[v/s for v,s in zip(coords,(report['width'],report['height'])*2)]
        if any(iou(b,x['crop_box'])>.7 for x in chosen):
            skipped.append(dict(id=r['id'],reason='overlapping_review_crop'));continue
        if len(chosen)>=limit:
            skipped.append(dict(id=r['id'],reason='budget'));continue
        chosen.append(dict(id=r['id'],source_rect=coords,crop_box=b,quality=r['quality'],status=r['status']))
    return dict(schema='jarvis-label-priority-v181',source_sha256=q['source_sha256'],report_sha256=q['report_sha256'],quality_sha256=digest(encoded(q)),limit=limit,selected=chosen,skipped=skipped,**FLAGS)
