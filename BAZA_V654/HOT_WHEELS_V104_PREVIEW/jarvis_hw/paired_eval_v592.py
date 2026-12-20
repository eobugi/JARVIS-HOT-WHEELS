"""Paired evaluation on explicitly labelled cases; no claim of independence."""
def compare(cases):
    seen=set(); counts=dict(total=0,known=0,unknown=0,baseline_correct=0,ready_correct=0,
                            ready_wrong=0,withheld_correct=0,withheld_wrong=0)
    for case in cases:
        key=case['id']; truth=case['truth']; row=case['result']
        if not isinstance(key,str) or not key.strip() or key in seen: raise ValueError('Invalid or duplicate case ID')
        if truth is not None and (not isinstance(truth,str) or not truth.strip()): raise ValueError('Invalid truth')
        seen.add(key); counts['total']+=1; counts['known' if truth is not None else 'unknown']+=1
        opts=row.get('candidates',[]); correct=bool(opts and truth is not None and opts[0].get('variant')==truth)
        counts['baseline_correct']+=correct
        ready=row.get('quality_review_ready') is True
        if ready and not opts: raise ValueError('Ready without candidate')
        counts[('ready_' if ready else 'withheld_')+('correct' if correct else 'wrong')]+=1
    n=counts['ready_correct']+counts['ready_wrong']
    return dict(counts,ready_precision=counts['ready_correct']/n if n else None,
                ready_coverage=n/counts['total'] if counts['total'] else None,independence_verified=False)
