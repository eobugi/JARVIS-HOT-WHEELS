"""Freeze a prospective blind test and detect exact/near reused development photos."""
import io
from pathlib import Path
from PIL import Image, ImageOps
from .workflow import digest, read_input
from .transfer import encoded, hash_ok
from .holdout_v48 import known_hashes, validate


def fingerprints(blob):
    with Image.open(io.BytesIO(blob)) as src:
        if src.width*src.height > 24_000_000 or getattr(src,'n_frames',1)!=1: raise ValueError('Unsupported image')
        im=ImageOps.exif_transpose(src).convert('L')
    out=[]
    for _ in range(4):
        p=list(im.resize((9,8),Image.Resampling.LANCZOS).tobytes())
        out.append(sum((p[y*9+x]>p[y*9+x+1])<< (y*8+x) for y in range(8) for x in range(8)))
        im=im.transpose(Image.Transpose.ROTATE_90)
    return out


def freeze(root, paths, known, photos):
    root=Path(root).resolve(); paths=sorted(set(paths))
    if not paths or not known or not all(hash_ok(h) for h in known):raise ValueError('Missing freeze inputs')
    files={}
    for name in paths:
        p=root/name
        if p.resolve().is_relative_to(root) is False or p.is_symlink():raise ValueError('Unsafe path')
        files[name]=digest(read_input(p))
    pics={digest(b):fingerprints(b) for b in photos}
    if not set(pics)<=set(known):raise ValueError('Unregistered development photo')
    return dict(schema='jarvis-holdout-protocol-v110',files=files,known=sorted(set(known)),fingerprints=pics,near_distance=5,metrics=['eligible_top1','eligible_top3','wrong_top1','unmatched_regions'],independence_verified=False)


def gate(root, frozen, expected_hash, blob, ref):
    if frozen.get('schema')!='jarvis-holdout-protocol-v110' or digest(encoded(frozen))!=expected_hash:raise ValueError('Freeze hash mismatch')
    root=Path(root).resolve()
    for n,h in frozen['files'].items():
        p=root/n
        if not p.resolve().is_relative_to(root) or digest(read_input(p))!=h:raise ValueError('Frozen code or catalogue changed')
    h=digest(blob)
    if h in set(frozen['known'])|known_hashes():raise ValueError('Known development image')
    f=fingerprints(blob)
    if any((a^b).bit_count()<=frozen['near_distance'] for a in f for vals in frozen['fingerprints'].values() for b in vals):raise ValueError('Possible reused development image')
    validate(ref,blob,set(frozen['known']))
    if ref['kind']!='independent_unverified':raise ValueError('Prospective reference required')
    return dict(schema='jarvis-holdout-intake-v110',photo_sha256=h,freeze_sha256=expected_hash,reference_sha256=digest(encoded(ref)),exact_and_near_check='passed',known_images_without_fingerprints=sorted(set(frozen['known'])-set(frozen['fingerprints'])),independence_verified=False,reviewer_claim_only=True)


def evaluate(root,frozen,expected_hash,scan,blob,ref,catalog):
    """Run fixed V46 baseline vs V105/106 on one identical saved scan; no reference input to rankers."""
    from .evidence import validate_observations,FLAGS
    from .replay_v46 import run
    from .distorted_v105 import Distorted
    from .fusion_v106 import Fusion
    from .ranking_guard_v103 import evaluate as metrics
    receipt=gate(root,frozen,expected_hash,blob,ref)
    validate_observations(scan)
    if scan['source_sha256']!=digest(blob) or (scan['width'],scan['height'])!=(ref['width'],ref['height']):raise ValueError('Wrong scan')
    root=Path(root).resolve();name=str(Path(catalog).resolve().relative_to(root))
    if name not in frozen['files']:raise ValueError('Catalogue not frozen')
    # Require the actual imported ranking package to be covered by the freeze.
    for p in Path(__file__).resolve().parent.glob('*.py'):
        if p.name=='__init__.py':continue
        n=str(p.relative_to(root))
        if n not in frozen['files']:raise ValueError('Ranking code not frozen: '+n)
    cat,_,_,before=run(scan,catalog);after=Fusion(cat).apply(Distorted(cat).apply(before))
    fixed=dict(source_sha256=scan['source_sha256'],rows=[r for r in ref['regions'] if r['expected'] is not None])
    result={}
    for label,report in [('v46',before),('v105_v106',after)]:
        m=metrics(report,fixed,cat);m['kind']='independent_unverified';m['false_top1_eligible']=sum(bool(r['top1']) and not r['top1_hit'] for r in m['details'] if r['scope']=='eligible');result[label]=m
    return dict(schema='jarvis-holdout-result-v110',receipt=receipt,scan_sha256=digest(encoded(scan)),unknown_labels=sum(r['expected'] is None for r in ref['regions']),metrics=result,independence_verified=False,native_ocr_executed=False,**FLAGS)
