"""Conservative retrieval. No confidence probabilities or valuation."""
from .retrieval_v452 import compile_bank,retrieve
from .align_v456 import template,align
from io import BytesIO
from PIL import Image

def prepare(records):
    records=list(records)
    return compile_bank(records),{r['sha256']:template(Image.open(BytesIO(r['image']))) for r in records}

def search(im,bank,parent,text=''):
    entries,templates=bank
    q=template(im)
    best={}
    for entry in entries:
        found=retrieve(im,[entry],parent,text)['candidates']
        if not found:continue
        row=found[0]
        fit=align(q,templates[row['sha256']])
        row.update(alignment=fit,combined=.38*row['fusion']+.62*fit['score'])
        name=row['variant'].casefold().strip()
        if name not in best or best[name]['combined']<row['combined']:best[name]=row
    options=sorted(best.values(),key=lambda r:(-r['combined'],r['variant']))
    gap=options[0]['combined']-options[1]['combined'] if len(options)>1 else 0
    if not options or options[0]['combined']<.66:reason='weak'
    elif gap<.045:reason='ambiguous'
    elif not options[0]['reviewed']:reason='provisional'
    else:reason='proposal'
    return dict(reason=reason,margin=gap,candidates=options[:3],confirmed=False,valuation_allowed=False)
