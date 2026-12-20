"""Measure useful and incorrect review proposals separately from retrieval."""
from .metrics_v483 import evaluate

def measure(cases):
    cases=list(cases); report=evaluate(cases)
    correct=wrong=0
    for case in cases:
        row=case['result']; opts=row.get('candidates',[])
        if row.get('review_state')=='review_required':
            if not opts: raise ValueError('Review without candidate')
            if case['truth'] is not None and opts[0]['variant']==case['truth']: correct+=1
            else: wrong+=1
    return dict(report,correct_reviews=correct,wrong_reviews=wrong,review_precision=correct/(correct+wrong) if correct+wrong else None,known_correct_review_rate=correct/report['known'] if report['known'] else None)
