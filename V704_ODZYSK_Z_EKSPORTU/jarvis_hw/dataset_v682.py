"""Paired descriptive transitions, without tuning on the holdout."""
from .dataset_v680 import OUTCOMES,IDENTITY


def transitions(left,right):
    if len(left)!=len(right): raise ValueError('unpaired cases')
    matrix={k:{j:0 for j in OUTCOMES} for k in OUTCOMES}; rows=[]
    for a,b in zip(left,right):
        if any(a[k]!=b[k] for k in IDENTITY): raise ValueError('unpaired identity')
        old,new=a['outcome'],b['outcome']; matrix[old][new]+=1
        rows.append(dict(id=a['id'],collection_id=a['collection_id'],before=old,after=new,predicted_before=a['predicted'],predicted_after=b['predicted']))
    wrong={'wrong_known','wrong_unknown'}
    return dict(total=len(rows),matrix=matrix,unchanged=sum(r['before']==r['after'] for r in rows),new_wrong=sum(r['before'] not in wrong and r['after'] in wrong for r in rows),resolved_wrong=sum(r['before'] in wrong and r['after'] not in wrong for r in rows),gained_correct=sum(r['before']!='accepted_correct' and r['after']=='accepted_correct' for r in rows),lost_correct=sum(r['before']=='accepted_correct' and r['after']!='accepted_correct' for r in rows),rows=rows)
