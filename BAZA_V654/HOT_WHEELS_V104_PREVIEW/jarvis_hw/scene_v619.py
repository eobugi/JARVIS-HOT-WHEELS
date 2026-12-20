"""Opt-in V594 scan with V615 spatial detail diagnostics."""
from PIL import Image, ImageOps
from io import BytesIO
from .scene_v594 import scan as baseline
from .detail_v615 import catalog, inspect, summarize
from .state_v508 import seal
from .ambiguity_v575 import valid_score

def scan(raw, refs, *, detail_margin=.15, **options):
    if not valid_score(detail_margin): raise ValueError('Invalid detail margin')
    refs, bank = catalog(refs)
    report = baseline(raw, refs, **options)
    with Image.open(BytesIO(raw)) as src:
        im = ImageOps.exif_transpose(src).convert('RGB')
    rows = [inspect(r,im,bank,detail_margin) for r in report.get('rows',[])]
    deferred = [inspect(r,im,bank,detail_margin) for r in report.get('deferred',[])]
    return seal(dict(report,rows=rows,deferred=deferred,detail_diagnostics=summarize(rows+deferred)))
