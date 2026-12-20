"""Validate the decision ledger against the frozen holdout and metric counts."""
from collections import Counter
from .dataset_v670 import score, _text, _hash
from .dataset_v677 import checked

IDENTITY=('id','collection_id','source_sha256','truth')
OUTCOMES=('accepted_correct','wrong_known','wrong_unknown','withheld')
REASONS={'missing_candidate','review_not_ready','invalid_score','below_threshold'}


def ledger(envelope):
    report=checked(envelope)
    outer=report['experiment']
    if outer is None or outer['report']['status']!='experiment_completed':
        raise ValueError('completed holdout required')
    ex=outer['report']; spec=ex['trial_spec']['report']; d=ex['decision_ledger']
    rows=d['rows']; cases=spec['holdout']; threshold=d['threshold']
    if not score(threshold) or not isinstance(rows,list) or not isinstance(cases,list) or not 1<=len(rows)==len(cases)<=80:
        raise ValueError('invalid holdout size or threshold')
    counts=Counter(); reasons=Counter(); seen=set()
    for r,c in zip(rows,cases):
        if any(r[k]!=c[k] for k in IDENTITY) or not _text(r['id']) or not _text(r['collection_id']) or not _hash(r['source_sha256']) or r['id'] in seen:
            raise ValueError('ledger identity mismatch')
        seen.add(r['id']); truth=r['truth']; pred=r['predicted']; val=r['score']; outcome=r['outcome']; why=r['reasons']
        if truth is not None and not _text(truth): raise ValueError('invalid truth')
        if pred is not None and not isinstance(pred,str): raise ValueError('invalid prediction')
        if val is not None and not score(val): raise ValueError('invalid score')
        if not isinstance(why,dict) or not set(why)<=REASONS or any(type(v) is not int or v!=1 for v in why.values()): raise ValueError('invalid reasons')
        if bool('missing_candidate' in why)!= (not isinstance(pred,str) or not pred.strip()): raise ValueError('candidate reason mismatch')
        if bool('invalid_score' in why)!=(val is None) or bool('below_threshold' in why)!=(val is not None and val<threshold): raise ValueError('score reason mismatch')
        known=truth is not None; correct=known and pred==truth
        expected='withheld' if why else 'accepted_correct' if correct else 'wrong_known' if known else 'wrong_unknown'
        if outcome!=expected: raise ValueError('decision mismatch')
        counts['total']+=1; counts['known' if known else 'unknown']+=1; counts['baseline_correct']+=int(correct); counts[outcome]+=1
        if why: counts['withheld_correct']+=int(correct); reasons.update(why)
        else: counts['accepted']+=1
    keys=('total','known','unknown','baseline_correct','withheld','withheld_correct','accepted','accepted_correct','wrong_known','wrong_unknown')
    metrics=d['overall']
    if any(type(metrics[k]) is not int or metrics[k]!=counts[k] for k in keys) or metrics['reasons']!=dict(reasons): raise ValueError('ledger totals mismatch')
    for k,a,b in [('precision','accepted_correct','accepted'),('coverage','accepted','total'),('known_recall','accepted_correct','known'),('unknown_false_accept_rate','wrong_unknown','unknown')]:
        expected=counts[a]/counts[b] if counts[b] else None
        if metrics[k]!=expected or isinstance(metrics[k],bool): raise ValueError('ledger ratio mismatch')
    return report,ex,rows
