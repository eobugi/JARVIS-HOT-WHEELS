"""Prepare a case review queue from paired validated holdout decisions."""
from .dataset_v682 import transitions


def review(left,right):
    transitions(left,right)
    queue=[]
    for a,b in zip(left,right):
        flags=[]
        if b['outcome'] in ('wrong_known','wrong_unknown'): flags.append('current_wrong')
        if a['outcome']=='accepted_correct' and b['outcome']!='accepted_correct': flags.append('lost_correct')
        if b['outcome']=='withheld': flags.append('current_withheld')
        if a['predicted']!=b['predicted']: flags.append('prediction_changed')
        if a['outcome']!=b['outcome']: flags.append('decision_changed')
        if flags:
            queue.append(dict(id=b['id'],collection_id=b['collection_id'],source_sha256=b['source_sha256'],truth=b['truth'],flags=flags,before={k:a[k] for k in ('outcome','predicted','score','reasons')},after={k:b[k] for k in ('outcome','predicted','score','reasons')}))
    return queue
