"""Opt-in local search for overlapping cards. No ground truth at inference."""
from .locate_v461 import locate
from .merge_v462 import merge
from .rank_v474 import prepare,search
from PIL import Image,ImageOps,ImageStat
from io import BytesIO
from hashlib import sha256

def detect(raw,refs):
    parent=sha256(raw).hexdigest()
    refs=[r for r in refs if r.get('parent_sha256') and parent not in (r['parent_sha256'],r['sha256'])]
    if len(refs)>64:raise ValueError('Use a smaller reference set')
    bank=prepare(refs)
    with Image.open(BytesIO(raw)) as src:
        if src.width*src.height>24000000:raise ValueError('Image limit')
        im=ImageOps.exif_transpose(src).convert('RGB')
    models=[]
    for r in refs:
        with Image.open(BytesIO(r['image'])) as ref:
            models.append((r['variant'],ImageOps.exif_transpose(ref).convert('RGB').resize((96,40))))
    rows=[]
    if models and ImageStat.Stat(im.convert('L')).stddev[0]>8:
        for region in merge(locate(im,models)):
            crop=im.crop(region['box'])
            if ImageStat.Stat(crop.convert('L')).stddev[0]<14:continue
            rows.append(dict(region,**search(crop,bank,parent,False)))
    return bank,im,dict(photo=parent,rows=rows,automatic=True,confirmed=False,valuation_allowed=False)

from .shadow_v466 import lift
from .center_v467 import center
from .select_v468 import select

def scan(raw,refs):
    bank,im,report=detect(raw,refs)
    rows=[]
    for row in report['rows']:
        b=center(im,row['box'])
        adjusted,changed=lift(im.crop(b))
        initial=row['candidates']
        score=initial[0]['combined'] if initial else 0
        updated=dict(row,original=row['box'],lifted=False)
        if changed or list(b)!=list(row['box']):
            proposal=search(adjusted,bank,report['photo'],False)
            choices=proposal['candidates']
            if choices and choices[0]['combined']>score+.015:
                updated.update(proposal,box=b,lifted=changed)
        rows.append(updated)
    kept,deferred=select(rows)

    for row in kept:
        crop=im.crop(row['box'])
        if row['lifted']:crop=lift(crop)[0]
        row.update(search(crop,bank,report['photo']))
    return dict(photo=report['photo'],automatic=True,rows=kept,deferred=deferred,confirmed=False,valuation_allowed=False)
