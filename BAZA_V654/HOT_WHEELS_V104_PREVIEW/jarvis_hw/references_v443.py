"""Reference provenance and leakage controls. No remote fetch."""
from hashlib import sha256
from io import BytesIO
from PIL import Image,ImageOps
from .body_v438 import features

def index(records,excluded=None):
    rows=[]
    seen=set()
    for r in records:
        raw=r['image']
        digest=sha256(raw).hexdigest()
        if digest!=r['sha256'] or not r['source'].strip() or not r['variant'].strip():
            raise ValueError('Reference provenance')
        if digest in seen or (excluded and excluded in (digest,r.get('parent_sha256'))):
            raise ValueError('Duplicate or query reference')
        with Image.open(BytesIO(raw)) as im:
            if im.width*im.height>24000000:raise ValueError('Image too large')
            im=ImageOps.exif_transpose(im).convert('RGB')
            pixels=sha256(str(im.size).encode()+im.tobytes()).hexdigest()
            if pixels in seen:raise ValueError('Repeated pixels')
            seen.update((pixels,digest))
            f=features(im)
        if f is None:raise ValueError('No usable body')
        rows.append((r['variant'],r['source'],digest,f,r.get('reviewed') is True))
    return rows
