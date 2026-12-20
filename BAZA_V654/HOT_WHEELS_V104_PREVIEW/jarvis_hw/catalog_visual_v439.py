from difflib import SequenceMatcher
from PIL import ImageOps
import re
from .body_v438 import features
from .references_v443 import index
from .card_regions_v437 import regions,lower_card

def norm(s):
    return re.sub('[^a-z0-9]','',s.lower()[:200])

def rank(crop,catalog,ocr=''):
    q=features(crop)
    best={}
    if q:
        for name,source,digest,f,reviewed in catalog:
            parts={k:1-sum(abs(a-b) for a,b in zip(q[k],f[k]))/(2 if k=='color' else len(f[k])) for k in q}
            visual=.46*parts['color']+.32*parts['shape']+.22*parts['decals']
            text=SequenceMatcher(None,norm(ocr),norm(name)).ratio() if norm(ocr) else None
            score=visual if text is None else .93*visual+.07*text
            if name not in best or score>best[name]['score']:
                best[name]=dict(variant=name,source=source,sha256=digest,score=score,visual=visual,ocr=text,reviewed=reviewed,**parts)
    rows=sorted(best.values(),key=lambda x:(-x['score'],x['variant']))
    clear=(len(rows)>=2 and rows[0]['reviewed'] and rows[0]['visual']>=.78 and rows[0]['color']>=.6
           and rows[0]['score']-rows[1]['score']>=.08 and rows[0]['visual']>max(r['visual'] for r in rows[1:]))
    return dict(state='proposal' if clear else 'uncertain',candidates=rows[:5],features=q,
                confirmed=False,valuation_allowed=False)

def analyze(photo,records,columns=5,ocr_reader=None):
    catalog=index(records)
    im=ImageOps.exif_transpose(photo).convert('RGB')
    return [dict(box=b,**rank(lower_card(im,b),catalog,ocr_reader(im.crop(b)) if ocr_reader else '')) for b in regions(im,columns)]
