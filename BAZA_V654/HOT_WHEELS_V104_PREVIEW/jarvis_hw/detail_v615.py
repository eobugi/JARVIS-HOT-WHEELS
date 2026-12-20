"""Experimental spatial marking evidence; no ranking or identity decisions."""
from collections import Counter
from io import BytesIO
from PIL import Image, ImageOps
from .markings_v448 import signature
from .detail_v620 import compare
from .preflight_v520 import inspect as preflight
from .ambiguity_v575 import valid_score


def catalog(refs):
    refs, _ = preflight(refs)
    bank = {}
    for r in refs:
        key = r['sha256']
        if key not in bank:
            with Image.open(BytesIO(r['image'])) as src:
                bank[key] = signature(ImageOps.exif_transpose(src))
    return refs, bank


def inspect(row, im, bank, margin=.15):
    if not valid_score(margin):
        raise ValueError('Invalid detail margin')
    b = row.get('box')
    issues = []
    valid = (isinstance(b, (tuple,list)) and len(b)==4 and
             all(type(x) is int for x in b) and
             0<=b[0]<b[2]<=im.width and 0<=b[1]<b[3]<=im.height)
    query = signature(im.crop(b)) if valid else None
    if not valid: issues.append('invalid_detail_crop')
    if query is None: issues.append('query_markings_unavailable')
    evidence = []
    for c in row.get('candidates', []):
        key = c.get('sha256')
        ref = bank.get(key) if isinstance(key,str) else None
        orientation = compare(query,ref)
        score = orientation['best'] if orientation is not None else None
        evidence.append(dict(sha256=key,similarity=score,orientation=orientation,reviewed=c.get('reviewed') is True))
    preference = None
    if len(evidence)<2: issues.append('insufficient_detail_candidates')
    elif not all(e['reviewed'] and valid_score(e['similarity']) for e in evidence[:2]):
        issues.append('detail_evidence_unavailable')
    else:
        a,b = [e['similarity'] for e in evidence[:2]]
        if abs(a-b)<=margin: issues.append('detail_not_discriminative')
        else: preference = 'first' if a>b else 'second'
        if preference=='second': issues.append('detail_conflicts_with_rank')
    return dict(row,detail_evidence=evidence,detail_issues=issues,detail_preference=preference,
                confirmed=False,valuation_allowed=False)


def summarize(rows):
    return dict(total=len(rows),issue_counts=dict(sorted(Counter(i for r in rows for i in r['detail_issues']).items())),
                calibrated=False,accuracy_verified=False)
