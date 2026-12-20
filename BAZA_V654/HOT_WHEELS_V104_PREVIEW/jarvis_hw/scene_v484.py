"""Opt-in postprocessing of V479 proposals; no external actions."""
from .scene_v479 import scan as baseline
from .colour_v480 import describe
from .variants_v481 import rerank
from .review_v482 import review
from .shadow_v466 import lift
from PIL import Image,ImageOps
from io import BytesIO

def scan(raw,refs):
    refs=list(refs); report=baseline(raw,refs); colours={}
    for r in refs:
        with Image.open(BytesIO(r['image'])) as img:
            colours[r['sha256']]=describe(ImageOps.exif_transpose(img))
    with Image.open(BytesIO(raw)) as img:
        im=ImageOps.exif_transpose(img).convert('RGB')
    rows=[]
    for row in report['rows']:
        crop=im.crop(row['box'])
        if row.get('lifted'):crop=lift(crop)[0]
        rows.append(review(dict(row,candidates=rerank(row.get('candidates',[]),describe(crop),colours))))
    return dict(report,rows=rows,confirmed=False,valuation_allowed=False)
