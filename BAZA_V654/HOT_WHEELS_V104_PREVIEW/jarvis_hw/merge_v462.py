"""Consolidate sliding windows without assuming unique cars."""
def overlap(a,b):
    x,y,r,t=a
    u,v,s,w=b
    common=max(0,min(r,s)-max(x,u))*max(0,min(t,w)-max(y,v))
    return common/((r-x)*(t-y)+(s-u)*(w-v)-common)

def merge(rows,limit=32):
    groups=[]
    if not rows:return []
    scales={r["scale"] for r in rows}
    def quality(scale):
        costs=sorted(r["error"] for r in rows if r["scale"]==scale)
        return sum((costs+[30]*3)[:3])/3
    chosen=min(scales,key=lambda s:(quality(s),s))
    rows=[r for r in rows if r["scale"]==chosen]
    for row in sorted(rows,key=lambda x:x['error']):
        if row['error']>26:continue
        group=next((g for g in groups if overlap(g['box'],row['box'])>=.28),None)
        if group is None:
            if len(groups)>=limit:continue
            group=dict(box=row['box'],error=row['error'],hints=[])
            groups.append(group)
        if row['variant'] not in group['hints']:group['hints'].append(row['variant'])
    return groups
