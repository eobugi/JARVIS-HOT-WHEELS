"""V29: reference-based evaluation. Never present tuning/synthetic evidence as independent."""
from .rank import key
from .evidence import FLAGS

def evaluate(report,reference):
    if reference.get('source_sha256')!=report.get('source_sha256'): raise ValueError('Reference belongs to another photo')
    kind=reference.get('kind')
    if kind not in ('development','synthetic','independent_unverified'): raise ValueError('Declare reference provenance')
    rows=report['rows']; refs=reference['rows']
    if len({x['id'] for x in rows})!=len(rows) or len({x['id'] for x in refs})!=len(refs): raise ValueError('Duplicate ID')
    if {r['id'] for r in rows}!={r['id'] for r in refs}: raise ValueError('Reference must cover the same regions')
    by={r['id']:r for r in rows}; details=[]
    for ref in refs:
        expected=ref['expected']; r=by[ref['id']]; candidates=r['candidates']; names=[a['name'] for a in candidates]
        if expected is not None and (not isinstance(expected,str) or not expected.strip()): raise ValueError('Invalid reference')
        # Only the high-score, separated, scope-eligible suggestion counts as a proposal.
        proposed=names[0] if names and r['status']=='manual_review' else None
        details.append(dict(id=ref['id'],expected=expected,proposed=proposed,top1=names[0] if names else None,top3=names[:3],status=r['status'],correct_proposal=key(proposed)==key(expected) if proposed and expected else None,top3_hit=any(key(n)==key(expected) for n in names[:3]) if expected else None))
    known=[d for d in details if d['expected'] is not None]; proposals=[d for d in known if d['proposed']]; correct=sum(d['correct_proposal'] is True for d in proposals)
    div=lambda a,b:a/b if b else None
    return dict(kind=kind,independence_verified=False,reference_known=len(known),reference_unknown=len(details)-len(known),proposals=len(proposals),correct_proposals=correct,wrong_proposals=len(proposals)-correct,abstentions=len(known)-len(proposals),precision=div(correct,len(proposals)),recall=div(correct,len(known)),top3_recall=div(sum(d['top3_hit'] is True for d in known),len(known)),unknown_reference_proposals=sum(d['proposed'] is not None for d in details if d['expected'] is None),details=details,**FLAGS)
