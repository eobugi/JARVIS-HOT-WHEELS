from .shared_v470 import describe_once,compare
from .align_v535 import fit,shifts
from .paint_v472 import tone as paint,distance
from .badge_v473 import badge
from .align_v456 import template
from .retrieval_v452 import compile_bank
from PIL import Image,ImageOps
from io import BytesIO

from .bank_v525 import prepare as cached_prepare

def prepare(records):
    return cached_prepare(_build, records)

def _build(records):
    records=list(records)
    entries=compile_bank(records)
    bank=[]
    for entry,r in zip(entries,records):
        with Image.open(BytesIO(r['image'])) as img:
            im=ImageOps.exif_transpose(img)
            bank.append((entry,shifts(template(im)),paint(im),badge(im)))
    return bank

from .query_v530 import prepare as cached_query

def _describe_query(im):
    return describe_once(im),template(im),paint(im),badge(im)

def search(im,bank,parent,enhance=True):
    if not parent:raise ValueError('Missing provenance')
    query,q,hue,patch=cached_query(im,_describe_query)
    best={}
    for entry,variants,color,sign in bank:
        row=compare(query,entry,parent)
        if not row:continue
        aligned=fit(q,variants)
        base=.38*row['fusion']+.62*aligned['score']
        diff=distance(hue,color)
        change=0
        if enhance:
            if diff is not None:change+=.13*max(-1,1-diff/19)
            if patch and sign:change+=.10
            if patch!=sign:change-=.035
        row.update(alignment=aligned,base=base,hue_difference=diff,badge_match=patch and sign,
                   combined=max(0,min(1,base+change)))
        key=row['variant'].strip().casefold()
        if key not in best or best[key]['combined']<row['combined']:best[key]=row
    options=sorted(best.values(),key=lambda x:(-x['combined'],x['variant']))
    gap=options[0]['combined']-options[1]['combined'] if len(options)>1 else 0
    if not options or options[0]['combined']<.66:reason='weak'
    elif gap<.045:reason='ambiguous'
    elif not options[0]['reviewed']:reason='provisional'
    else:reason='proposal'
    return dict(reason=reason,margin=gap,candidates=options[:3],confirmed=False,valuation_allowed=False)
