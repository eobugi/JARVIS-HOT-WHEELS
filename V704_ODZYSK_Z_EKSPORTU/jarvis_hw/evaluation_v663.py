"""Expose concentration of evaluation errors by declared collection."""
from .calibration_v595 import evaluate


def by_collection(cases,threshold):
    cases=list(cases); overall=evaluate(cases,threshold)
    groups={}
    for c in cases: groups.setdefault(c['collection_id'],[]).append(c)
    rows=[dict(collection_id=key,**evaluate(groups[key],threshold)) for key in sorted(groups)]
    def macro(key):
        v=[r[key] for r in rows if r[key] is not None]
        return dict(mean=sum(v)/len(v) if v else None,eligible_collections=len(v))
    return dict(collections=rows,collection_count=len(rows),macro={k:macro(k) for k in ('precision','coverage','known_recall','unknown_false_accept_rate')},overall=overall,independence_verified=False,interpretation='descriptive only; collections are declared and may be dependent')
