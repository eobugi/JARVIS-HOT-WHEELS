"""Describe declared variant coverage without guessing identities or labels."""
from collections import defaultdict


def coverage(data):
    groups=defaultdict(lambda: dict(references=0,reviewed_references=0,calibration=0,holdout=0))
    for r in data['refs']:
        row=groups[r['variant']]; row['references']+=1; row['reviewed_references']+=int(r.get('reviewed') is True)
    unknown={}
    for split in ('calibration','holdout'):
        unknown[split]=0
        for r in data[split]:
            if r['truth'] is None: unknown[split]+=1
            else: groups[r['truth']][split]+=1
    rows=[]
    for variant, counts in sorted(groups.items()):
        issues=[k for k,n in counts.items() if not n]
        rows.append(dict(variant=variant,**counts,missing=issues))
    return dict(variants=rows,unknown=unknown,complete_declared_coverage=bool(rows) and all(not r['missing'] for r in rows),independence_verified=False,labels_verified=False)
