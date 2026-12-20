"""Experimental reference-image diagnostics, not calibrated recognition confidence."""
from hashlib import sha256
from io import BytesIO
from PIL import Image, ImageOps, ImageStat, ImageFilter
from .preflight_v520 import inspect as preflight
from .ambiguity_v575 import valid_score

def measure(raw):
    with Image.open(BytesIO(raw)) as src:
        if src.width*src.height>24_000_000 or getattr(src,'n_frames',1)!=1:
            raise ValueError('Reference dimensions/frames')
        im=ImageOps.exif_transpose(src).convert('L')
        w,h=im.size
        im.thumbnail((128,128))
        stat=ImageStat.Stat(im)
        histogram=im.histogram(); count=sum(histogram)
        return dict(width=w,height=h,contrast=stat.stddev[0]/127.5,
                    edge_energy=ImageStat.Stat(im.filter(ImageFilter.FIND_EDGES).crop((1,1,im.width-1,im.height-1))).mean[0]/255 if min(im.size)>2 else 0.,
                    dark_fraction=sum(histogram[:16])/count,bright_fraction=sum(histogram[240:])/count)

def catalog(refs):
    refs,_=preflight(refs)
    result={}
    for r in refs:
        key=r['sha256']
        if key not in result: result[key]=measure(r['image'])
    return refs,result

def flags(metrics):
    if metrics is None: return ['reference_quality_unknown']
    issues=[]
    if min(metrics['width'],metrics['height'])<32: issues.append('reference_small')
    if metrics['contrast']<.06: issues.append('reference_low_contrast')
    if metrics['edge_energy']<.015: issues.append('reference_low_detail')
    if max(metrics['dark_fraction'],metrics['bright_fraction'])>.9: issues.append('reference_extreme_exposure')
    return issues

def annotate(row, catalog):
    evidence=[]
    for candidate in row.get('candidates',[]):
        key=candidate.get('sha256'); metrics=catalog.get(key) if isinstance(key,str) else None
        issues=flags(metrics)
        if candidate.get('reviewed') is not True: issues.append('reference_unreviewed')
        evidence.append(dict(sha256=key,metrics=dict(metrics) if metrics is not None else None,issues=issues,
                             colour_evidence_available=type(candidate.get('hue_difference')) in (int,float) and valid_score(candidate['hue_difference']/180),
                             marking_evidence_positive=candidate.get('badge_match') is True))
    return dict(row,reference_quality_evidence=evidence)
