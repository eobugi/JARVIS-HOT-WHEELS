"""Auto card crops or explicit external regions, with optional OCR panel."""
from .scale_v441 import detect
from .straighten_v445 import straighten
from .card_regions_v437 import lower_card
from .clean_v446 import filter_words
from .guard_v457 import prepare,search
from PIL import Image,ImageOps
from io import BytesIO
from hashlib import sha256

def scan(raw,refs,desk=None,boxes=None):
    digest=sha256(raw).hexdigest()
    if desk is not None and digest!=desk['photo_sha256']:raise ValueError('OCR mismatch')
    with Image.open(BytesIO(raw)) as src:
        if src.width*src.height>24000000:raise ValueError('Image size')
        im=ImageOps.exif_transpose(src).convert('RGB')
    auto=boxes is None
    if auto:boxes=detect(im)['boxes']
    bank=prepare(refs)
    results=[]
    for b in boxes:
        x,y,r,t=b
        if not(0<=x<r<=im.width and 0<=y<t<=im.height):raise ValueError('Invalid ROI')
        crop=im.crop(b)
        angle=0
        if auto:
            card,angle=straighten(crop)
            crop=lower_card(card,(0,0,*card.size))
        obs=[]
        for row in (desk or {}).get('rows',[]):
            for o in row['observations']:
                l,u,a,v=o['box']
                if x<=(l+a)*im.width/2<r and y<=(u+v)*im.height/2<t:obs.append(o)
        text,_=filter_words(obs)
        results.append(dict(box=b,angle=angle,ocr=text,**search(crop,bank,digest,text)))
    return dict(photo=digest,automatic=auto,rows=results)
