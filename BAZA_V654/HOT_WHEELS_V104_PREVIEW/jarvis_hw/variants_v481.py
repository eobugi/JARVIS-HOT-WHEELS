"""Rerank only existing proposals; keep original evidence for audit."""
from .colour_v480 import penalty

def rerank(options,query,reference_colours):
    rows=[]
    for original in options:
        row=dict(original); ref=reference_colours.get(row.get('sha256'))
        p=penalty(query,ref) if ref is not None else 0.
        row.update(v479_combined=row['combined'],colour_penalty=p,combined=max(0,row['combined']-p))
        rows.append(row)
    return sorted(rows,key=lambda r:(-r['combined'],str(r.get('variant',''))))
