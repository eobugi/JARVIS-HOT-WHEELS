"""Per-scan header reuse, preserving the aggregate logical pixel budget."""
from hashlib import sha256
from io import BytesIO
from PIL import Image
from .budget_v495 import bounded

def inspect(refs, pixel_limit=48_000_000):
    rows=[dict(r) for r in bounded(refs)]
    cache={}; total=hits=0
    for r in rows:
        raw=r['image']; key=sha256(raw).hexdigest()
        if key!=r.get('sha256'): raise ValueError('Reference digest mismatch')
        if key in cache: pixels=cache[key]; hits+=1
        else:
            with Image.open(BytesIO(raw)) as im:
                pixels=im.width*im.height
                if pixels>24_000_000 or getattr(im,'n_frames',1)!=1: raise ValueError('Reference dimensions/frames')
            cache[key]=pixels
        total+=pixels
        if total>pixel_limit: raise ValueError('Aggregate pixel limit')
    return rows,dict(input_pixels=total,header_reads=len(cache),header_reuses=hits)
