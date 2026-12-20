"""Preflight aggregate decoded-pixel budget before reference decoding."""
from io import BytesIO
from PIL import Image
from .budget_v495 import bounded

def preflight(refs, pixel_limit=48_000_000):
    refs=bounded(refs)
    total=0
    for r in refs:
        with Image.open(BytesIO(r['image'])) as im:
            pixels=im.width*im.height
            if pixels>24_000_000 or getattr(im,'n_frames',1)!=1:
                raise ValueError('Reference dimensions/frames')
            total+=pixels
            if total>pixel_limit: raise ValueError('Aggregate pixel limit')
    return refs,total
