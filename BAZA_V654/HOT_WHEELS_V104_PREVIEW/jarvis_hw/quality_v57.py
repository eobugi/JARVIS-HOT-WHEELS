"""Audit input OCR quality, not recognition accuracy or physical counts."""
from collections import Counter
from statistics import median
from .evidence import FLAGS,validate_observations
from .label_groups import group
from .transfer import encoded
from .workflow import digest

def audit(scan):
    obs=validate_observations(scan); groups,unassigned=group(scan)
    heights=[(o['box'][3]-o['box'][1])*scan['height'] for o in obs]
    small=[f'O{i:05d}' for i,h in enumerate(heights,1) if h<12]
    rows=[]
    for ident,box,reads in groups:
        h=(box[3]-box[1])*scan['height']
        rows.append(dict(id=ident,box=box,height_px=round(h,2),reads=len(reads),tiles=len({o['tile'] for o in reads}),small_height=h<12,read_ids=[o['id'] for o in reads]))
    return dict(schema='jarvis-input-quality-v57',source_sha256=scan['source_sha256'],scan_sha256=digest(encoded(scan)),width=scan['width'],height=scan['height'],observations=len(obs),tiles=len({o['tile'] for o in obs}),confidence_below_half=sum(o['confidence']<.5 for o in obs),median_box_height_px=round(median(heights),2) if heights else None,small_box_threshold_px=12,small_read_ids=small,text_regions=rows,unassigned_reasons=dict(Counter(o['reason'] for o in unassigned)),unassigned_ids=[o['id'] for o in unassigned],threshold_is_heuristic=True,**FLAGS)
