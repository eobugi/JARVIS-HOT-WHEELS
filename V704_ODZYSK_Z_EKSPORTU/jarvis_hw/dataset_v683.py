"""Descriptive paired changes per declared collection and overall ratios."""
from .dataset_v682 import transitions


def changes(left,right,old,new):
    groups={}
    for a,b in zip(left,right):
        l,r=groups.setdefault(a['collection_id'],([],[])); l.append(a); r.append(b)
    by=[]
    for key,(a,b) in sorted(groups.items()):
        result=transitions(a,b); result.pop('rows'); by.append(dict(collection_id=key,**result))
    ratios={}
    for k in ('precision','coverage','known_recall','unknown_false_accept_rate'):
        a,b=old[k],new[k]; ratios[k]=dict(before=a,after=b,delta=None if a is None or b is None else b-a)
    return dict(collections=by,ratios=ratios,independence_verified=False,interpretation='descriptive paired comparison, not a significance test')
