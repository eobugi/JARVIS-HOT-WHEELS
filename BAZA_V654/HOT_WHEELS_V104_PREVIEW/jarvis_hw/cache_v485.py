"""Per-scan reference colour cache, keyed by verified content."""
from hashlib import sha256
from io import BytesIO
from PIL import Image, ImageOps
from .colour_v480 import describe

def reference_colours(records):
    result={}
    for r in records:
        raw=r['image']; digest=sha256(raw).hexdigest()
        if r['sha256']!=digest: raise ValueError('Reference digest mismatch')
        if digest not in result:
            with Image.open(BytesIO(raw)) as im:
                if im.width*im.height>24000000: raise ValueError('Reference image limit')
                result[digest]=describe(ImageOps.exif_transpose(im))
    return result
