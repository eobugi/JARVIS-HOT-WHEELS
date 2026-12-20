"""Explicit labelled crop evaluation; unknown means absent from reference bank."""
def evaluate(cases):
    cases=list(cases); seen=set(); known=unknown=top1=top3=false_review=reviewed=0
    for c in cases:
        key=c['id']; truth=c['truth']; row=c['result']
        if not key or key in seen:raise ValueError('Duplicate or missing case id')
        seen.add(key)
        names=[r['variant'] for r in row.get('candidates',[])][:3]
        offered=row.get('review_state')=='review_required'
        reviewed+=offered
        if truth is None:
            unknown+=1; false_review+=offered
        else:
            known+=1; top1+=bool(names and names[0]==truth); top3+=truth in names
    if not seen:raise ValueError('Empty evaluation')
    return dict(total=len(seen),known=known,unknown=unknown,top1=top1,top3=top3,reviewed=reviewed,false_review=false_review,unknown_false_review_rate=false_review/unknown if unknown else None)
