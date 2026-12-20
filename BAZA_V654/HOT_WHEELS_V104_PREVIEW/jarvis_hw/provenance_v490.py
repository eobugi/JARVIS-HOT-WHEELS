"""Validate reference bytes and metadata before local recognition."""
from hashlib import sha256
from PIL import Image, ImageOps
from io import BytesIO
import re

def digest_ok(x):
    return isinstance(x,str) and re.fullmatch('[0-9a-f]{64}',x) is not None

def validate(r):
    if not isinstance(r.get('variant'),str) or not r['variant'].strip(): raise ValueError('Missing variant')
    raw=r.get('image')
    if not isinstance(raw,bytes) or len(raw)>20_000_000: raise ValueError('Reference byte limit/type')
    if sha256(raw).hexdigest()!=r.get('sha256'): raise ValueError('Reference digest mismatch')
    if not digest_ok(r.get('parent_sha256')): raise ValueError('Unverified parent format')
    with Image.open(BytesIO(raw)) as im:
        if im.width*im.height>24_000_000 or getattr(im,'n_frames',1)!=1: raise ValueError('Unsupported reference image')
        pix=ImageOps.exif_transpose(im).convert('RGB')
        return sha256(str(pix.size).encode()+pix.tobytes()).hexdigest()
