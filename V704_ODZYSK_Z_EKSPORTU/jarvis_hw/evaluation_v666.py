"""Case-level decisions from the existing metric implementation, without raw images."""
from .calibration_v595 import evaluate,score


def decisions(cases, threshold):
    cases=list(cases); overall=evaluate(cases,threshold); rows=[]
    for c in cases:
        m=evaluate([c],threshold); r=c['result']; top=(r.get('candidates') or [{}])[0]
        outcome=next(k for k in ('withheld','accepted_correct','wrong_known','wrong_unknown') if m[k])
        rows.append(dict(id=c['id'],collection_id=c['collection_id'],source_sha256=c['source_sha256'],truth=c['truth'],predicted=top.get('variant') if isinstance(top.get('variant'),str) else None,score=top.get('combined') if score(top.get('combined')) else None,outcome=outcome,reasons=m['reasons'],prediction_status=c.get('prediction_status','not_recorded')))
    return dict(rows=rows,overall=overall,threshold=threshold,production_change=False)
