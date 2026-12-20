from .collection_v463 import scan as baseline
from .guard_v457 import prepare,search
from .shadow_v466 import lift
from .center_v467 import center
from .select_v468 import select
from PIL import Image,ImageOps
from io import BytesIO
from hashlib import sha256

def refine(raw,refs,report):
    if sha256(raw).hexdigest()!=report['photo']:raise ValueError('Wrong source')
    bank=prepare([r for r in refs if r.get('parent_sha256') and report['photo'] not in (r['parent_sha256'],r['sha256'])])
    with Image.open(BytesIO(raw)) as src:
        if src.width*src.height>24000000:raise ValueError('Size')
        im=ImageOps.exif_transpose(src).convert('RGB')
    rows=[]
    for row in report['rows']:
        b=center(im,row['box'])
        adjusted,changed=lift(im.crop(b))
        initial=row['candidates']
        score=initial[0]['combined'] if initial else 0
        updated=dict(row,original=row['box'],lifted=False)
        if changed or list(b)!=list(row['box']):
            proposal=search(adjusted,bank,report['photo'])
            choices=proposal['candidates']
            if choices and choices[0]['combined']>score+.015:
                updated.update(proposal,box=b,lifted=changed)
        rows.append(updated)
    kept,deferred=select(rows)
    return dict(photo=report['photo'],automatic=True,rows=kept,deferred=deferred,confirmed=False,valuation_allowed=False)

def scan(raw,refs):
    refs=list(refs)
    return refine(raw,refs,baseline(raw,refs))
