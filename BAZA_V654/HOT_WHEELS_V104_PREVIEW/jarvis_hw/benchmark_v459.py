from .guard_v457 import prepare,search
from .scene_v458 import scan
from PIL import Image
from io import BytesIO

def evaluate(refs,queries):
    parents={r['parent_sha256'] for r in refs}
    if any(q['parent_sha256'] in parents for q in queries):raise ValueError('Overlapping sources')
    bank=prepare(refs)
    rows=[]
    for q in queries:
        with Image.open(BytesIO(q['image'])) as im:
            rows.append(search(im,bank,q['parent_sha256']))
    return summarize(rows,[q['variant'] for q in queries],refs)

def summarize(rows,labels,refs):
    if len(rows)!=len(labels):raise ValueError('Missing labels')
    names={r['variant'] for r in refs}
    pairs=[(row,name) for row,name in zip(rows,labels) if name in names]
    ranks=[next((i for i,c in enumerate(row['candidates'],1) if c['variant']==name),None) for row,name in pairs]
    return dict(paired=len(pairs),top1=ranks.count(1),top3=sum(bool(r) for r in ranks),
                absent=len(rows)-len(pairs),weak_or_ambiguous_absent=sum(row['reason'] in ('weak','ambiguous') for row,name in zip(rows,labels) if name not in names),
                rows=rows,labels=labels,independent=False)
