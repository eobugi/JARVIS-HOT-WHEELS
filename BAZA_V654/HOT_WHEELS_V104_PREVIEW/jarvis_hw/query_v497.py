"""Validate local query before expensive reference work."""
from PIL import Image,ImageOps
from io import BytesIO
from hashlib import sha256

def identity(raw):
    if not isinstance(raw,bytes) or not raw or len(raw)>20_000_000: raise ValueError('Query bytes')
    with Image.open(BytesIO(raw)) as im:
        if im.width*im.height>24_000_000 or getattr(im,'n_frames',1)!=1: raise ValueError('Query dimensions/frames')
        pix=ImageOps.exif_transpose(im).convert('RGB')
        return sha256(str(pix.size).encode()+pix.tobytes()).hexdigest()
