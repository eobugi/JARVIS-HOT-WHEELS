"""Opt-in V474 extension. No network, alarms or confirmed identities."""
from .scene_v474 import scan as baseline
from .crop_v475 import alternatives
from .quality_v476 import quality
from .reject_v477 import gate
from .rank_v474 import prepare,search
from .shadow_v466 import lift
from .merge_v462 import overlap
from PIL import Image,ImageOps
from io import BytesIO

def refine_row(im,row,bank,parent,other_boxes=(),search_fn=search):
    original=tuple(row['box']); best=dict(row); best_quality=quality(im.crop(original))
    options=row.get('candidates',[]); best_score=options[0]['combined'] if options else 0
    for b in alternatives(original,im.size)[1:]:
        if any(overlap(b,o)>.38 and overlap(original,o)<=.38 for o in other_boxes):continue
        crop=im.crop(b); q=quality(crop)
        if q<best_quality+.025:continue
        if row.get('lifted'):crop=lift(crop)[0]
        proposal=search_fn(crop,bank,parent)
        choices=proposal['candidates']
        if choices and choices[0]['combined']>best_score+.025:
            best=dict(row,**proposal); best['box']=b; best_score=choices[0]['combined']; best_quality=q
    best['v479_original_box']=original; best['crop_quality']=best_quality
    return gate(best)

def scan(raw,refs):
    refs=list(refs); report=baseline(raw,refs); parent=report['photo']
    bank=prepare([r for r in refs if r.get('parent_sha256') and parent not in (r['parent_sha256'],r['sha256'])])
    with Image.open(BytesIO(raw)) as src:
        im=ImageOps.exif_transpose(src).convert('RGB')
    rows=report['rows']; out=[]
    for i,row in enumerate(rows):
        others=[r['box'] for r in out]+[r['box'] for r in rows[i+1:]]
        out.append(refine_row(im,row,bank,parent,others))
    return dict(report,rows=out,deferred=[gate(r) for r in report['deferred']],confirmed=False,valuation_allowed=False)
