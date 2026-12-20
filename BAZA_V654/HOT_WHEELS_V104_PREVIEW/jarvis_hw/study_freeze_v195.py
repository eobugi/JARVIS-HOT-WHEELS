"""Prospective comparison protocol, fixed code and known development photo inventory."""
from pathlib import Path
from .workflow import digest, read_input
from .transfer import encoded
from .holdout_protocol_v110 import fingerprints
from .holdout_v48 import known_hashes

ROOT=Path(__file__).resolve().parents[2]
SWIFT='JARVIS_HOT_WHEELS_RESEARCH_V24_PREVIEW/preview_v16/vision_boxes.swift'
DEV=('OCR_OFFLINE/PHOTO_01/photo.webp','OCR_OFFLINE/PHOTO_02/photo.webp','HOT_WHEELS_V104_PREVIEW/real_v42/photo.webp')
POLICY={'baseline':'tesseract-eng-psm11','trial':'vision-accurate-en-US-no-correction','metric':'exact-full-line-NFC-casefold-whitespace-unique-center','near_distance':5,'minimum_photos':2}

def freeze():
    paths=sorted((ROOT/'HOT_WHEELS_V104_PREVIEW/jarvis_hw').glob('*.py'))+[ROOT/SWIFT,ROOT/'HOT_WHEELS_V104_PREVIEW/known_development.json']
    files={str(p.relative_to(ROOT)):digest(read_input(p)) for p in paths}
    photos={digest(b):fingerprints(b) for b in (read_input(ROOT/n) for n in DEV)}
    return dict(schema='jarvis-study-v195',files=files,known=sorted(known_hashes(photos)),fingerprints=photos,policy=POLICY.copy(),independence_verified=False)

def verify(plan,anchor):
    if digest(encoded(plan))!=anchor or plan!=freeze():raise ValueError('Frozen protocol, source or development inventory changed')
    return plan

def screen(plan,blob,previous=()):
    h=digest(blob); f=fingerprints(blob)
    if h in plan['known'] or any(h==x['photo_sha256'] for x in previous):raise ValueError('Repeated or known image')
    others=list(plan['fingerprints'].values())+[x['fingerprints'] for x in previous]
    if any((a^b).bit_count()<=POLICY['near_distance'] for a in f for vals in others for b in vals):raise ValueError('Possible near duplicate')
    return f
