"""Local multi-view matching with query exclusion and per-variant grouping."""
from . import markings_v448 as marks,contour_v447 as shape
from .catalog_visual_v439 import rank,index
from PIL import Image,ImageOps
from io import BytesIO

def prepare(records,digest):
    records=list(records)
    rows=index(records,digest)
    out=[]
    for meta,record in zip(rows,records):
        with Image.open(BytesIO(record['image'])) as photo:
            im=ImageOps.exif_transpose(photo)
            out.append((meta,shape.outline(im),marks.signature(im)))
    return out

def compare(crop,refs,text):
    query=shape.outline(crop)
    ink=marks.signature(crop)
    result=rank(crop,[],text)
    result.update(outline=query,markings=ink)
    grouped={}
    for meta,contour,pattern in refs:
        options=rank(crop,[meta],text)['candidates']
        if not options:continue
        row=options[0]
        row['contour']=shape.similarity(query,contour)
        row['pattern']=marks.similarity(ink,pattern)
        visual=row['visual']
        for field,weight in [('contour',.25),('pattern',.18)]:
            if row[field] is not None:visual=(1-weight)*visual+weight*row[field]
        row['combined_visual']=visual
        row['score']=visual if row['ocr'] is None else .93*visual+.07*row['ocr']
        grouped.setdefault(row['variant'].casefold().strip(),[]).append(row)
    winners=[]
    for group in grouped.values():
        winner=max(group,key=lambda x:x['score'])
        winners.append(dict(winner,views=len(group)))
    winners.sort(key=lambda x:(-x['score'],x['variant']))
    result['candidates']=winners[:5]
    if len(winners)>1:
        top=winners[0]
        if (top['reviewed'] and top['color']>=.6 and top['combined_visual']>=.78
            and top['score']-winners[1]['score']>=.08
            and top['combined_visual']>max(r['combined_visual'] for r in winners[1:])):
            result['state']='proposal'
    return result
