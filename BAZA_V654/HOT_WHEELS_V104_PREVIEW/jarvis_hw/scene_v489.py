"""Opt-in V489 local scan; never confirms identities or authorizes actions."""
from .scene_v479 import scan as baseline
from .cache_v485 import reference_colours
from .evidence_v486 import conflicts
from .gate_v487 import inspect
from .colour_v480 import describe
from .variants_v481 import rerank
from .shadow_v466 import lift
from PIL import Image,ImageOps
from io import BytesIO
from hashlib import sha256

def scan(raw,refs):
    parent=sha256(raw).hexdigest()
    refs=[r for r in refs if r.get('parent_sha256') and parent not in (r['parent_sha256'],r['sha256'])]
    if len(refs)>64: raise ValueError('Use a smaller reference set')
    colours=reference_colours(refs); bad=conflicts(refs)
    report=baseline(raw,refs)
    with Image.open(BytesIO(raw)) as src:
        if src.width*src.height>24000000: raise ValueError('Image limit')
        im=ImageOps.exif_transpose(src).convert('RGB')
    rows=[]
    for row in report['rows']:
        crop=im.crop(row['box'])
        if row.get('lifted'): crop=lift(crop)[0]
        checked=inspect(row,bad)
        if checked['review_state'] in ('invalid_evidence','invalid_variants','invalid_order','reference_conflict'):
            rows.append(checked); continue
        rows.append(inspect(dict(row,candidates=rerank(row.get('candidates',[]),describe(crop),colours)),bad))
    deferred=[dict(inspect(r,bad),review_state='deferred',confirmed=False,valuation_allowed=False) for r in report['deferred']]
    return dict(report,rows=rows,deferred=deferred,confirmed=False,valuation_allowed=False)
