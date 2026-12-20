"""Seal prospective references and prepare identical, EXIF-oriented engine input."""
import io
from PIL import Image,ImageOps
from .workflow import digest
from .transfer import encoded
from .holdout_v48 import validate
from .study_freeze_v195 import verify,screen,POLICY

def canonical(blob):
    with Image.open(io.BytesIO(blob)) as src:
        if src.width*src.height>24_000_000 or getattr(src,'n_frames',1)!=1:raise ValueError('Unsupported image')
        im=ImageOps.exif_transpose(src).convert('RGB'); im.load()
    clean=Image.new('RGB',im.size);clean.paste(im);f=io.BytesIO();clean.save(f,'PNG')
    png=f.getvalue()
    if len(png)>30_000_000:raise ValueError('Canonical image too large')
    return png,list(clean.size)

def seal(plan,anchor,pairs):
    verify(plan,anchor)
    if not POLICY['minimum_photos']<=len(pairs)<=20:raise ValueError('Require 2 to 20 photos')
    rows=[];kinds=set()
    for blob,ref in pairs:
        fp=screen(plan,blob,rows);validate(ref,blob,set(plan['known']))
        if ref['kind'] not in ('independent_unverified','synthetic'):raise ValueError('Prospective or synthetic reference required')
        kinds.add(ref['kind'])
        png,size=canonical(blob)
        rows.append(dict(photo_sha256=digest(blob),reference_sha256=digest(encoded(ref)),png_sha256=digest(png),size=size,fingerprints=fp,known_labels=sum(r['expected'] is not None for r in ref['regions'])))
    if len(kinds)!=1:raise ValueError('Mixed reference provenance')
    if not sum(x['known_labels'] for x in rows):raise ValueError('No readable reference labels')
    return dict(schema='jarvis-study-seal-v196',protocol_sha256=anchor,photos=rows,kind=next(iter(kinds)),reference_timing_claim_only=True,independence_verified=False)

def check(plan,anchor,sealed,seal_hash,pairs):
    if digest(encoded(sealed))!=seal_hash or seal(plan,anchor,pairs)!=sealed:raise ValueError('Cohort or reference changed')
    return sealed
