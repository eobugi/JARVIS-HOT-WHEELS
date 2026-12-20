"""One-to-one maximum cardinality matching against partial labels."""
from .merge_v462 import overlap
def audit(report,labels,threshold=.5):
    rows=report['rows']
    if not 0<threshold<=1:raise ValueError('threshold')
    options=[]
    for label in labels:
        links=[(overlap(label['box'],row['box']),j) for j,row in enumerate(rows)]
        options.append([(v,j) for v,j in sorted(links,reverse=True) if v>=threshold])
    owner={}
    def assign(i,seen):
        for v,j in options[i]:
            if j in seen:continue
            seen.add(j)
            if j not in owner or assign(owner[j],seen):
                owner[j]=i
                return True
        return False
    for i in range(len(labels)):assign(i,set())
    details=[]
    for j,i in sorted(owner.items()):
        names=[c['variant'] for c in rows[j]['candidates']]
        name=labels[i]['variant']
        details.append(dict(region=j,expected=name,iou=overlap(labels[i]['box'],rows[j]['box']),
                            rank=names.index(name)+1 if name in names else None))
    return dict(expected=len(labels),windows=len(rows),located=len(details),
                unmatched=len(rows)-len(details),top1=sum(d['rank']==1 for d in details),
                top3=sum(bool(d['rank']) for d in details),details=details,threshold=threshold)
