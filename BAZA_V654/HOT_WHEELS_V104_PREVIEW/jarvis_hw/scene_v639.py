"""Optional diagnostic scan, preserving baseline ranking and action gates."""
from io import BytesIO
from PIL import Image,ImageOps
from .scene_v634 import scan as baseline
from .detail_v615 import catalog
from .detail_v635 import assess,summarize
from .markings_v448 import signature
from .state_v508 import seal
from .ambiguity_v575 import valid_score


def scan(raw,refs,*,vertical_margin=.15,**options):
    if not valid_score(vertical_margin): raise ValueError('Invalid margin')
    refs,bank=catalog(refs)
    report=baseline(raw,refs,**options)
    with Image.open(BytesIO(raw)) as src:
        im=ImageOps.exif_transpose(src).convert('RGB')
    def inspect(row):
        b=row.get('box'); valid=isinstance(b,(list,tuple)) and len(b)==4 and all(type(x) is int for x in b) and 0<=b[0]<b[2]<=im.width and 0<=b[1]<b[3]<=im.height
        return assess(row,signature(im.crop(b)) if valid else None,bank,vertical_margin)
    rows=[inspect(r) for r in report.get('rows',[])]
    deferred=[inspect(r) for r in report.get('deferred',[])]
    return seal(dict(report,rows=rows,deferred=deferred,vertical_diagnostics=summarize(rows+deferred)))
