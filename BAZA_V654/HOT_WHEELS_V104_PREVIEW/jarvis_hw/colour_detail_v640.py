"""Experimental chromatic marking evidence, never an identity decision."""
from collections import Counter
from colorsys import rgb_to_hsv
from io import BytesIO
from statistics import median
from PIL import Image, ImageOps, ImageFilter
from .mask_v442 import segment
from .preflight_v520 import inspect as preflight
from .ambiguity_v575 import valid_score


def histogram(pixels, base):
    bins=[0]*12
    for p in pixels:
        h,s,v=rgb_to_hsv(*(x/255 for x in p))
        if s<.25 or v<.12: continue
        # Relative chromatic contrast rather than absolute intensity.
        norm=lambda q: [x/max(1,sum(q)) for x in q]
        if sum(abs(a-b) for a,b in zip(norm(p),norm(base)))<.22: continue
        bins[int(h*12)%12]+=1
    return bins if sum(bins)>=8 else None


def signature(im):
    pair=segment(im.convert('RGB').resize((64,24)).filter(ImageFilter.MedianFilter(3)))
    if pair is None: return None
    mask,body=pair
    mask=mask.resize((48,16)); body=body.resize((48,16))
    pixels=[body.getpixel((x,y)) for y in range(4,13) for x in range(4,44) if mask.getpixel((x,y))>200]
    if len(pixels)<80: return None
    return histogram(pixels,tuple(map(median,zip(*pixels))))


def compare(a,b):
    def valid(s): return isinstance(s,(list,tuple)) and len(s)==12 and all(type(x) is int and 0<=x<=360 for x in s) and 8<=sum(s)<=360
    if not valid(a) or not valid(b): return None
    a=[x/sum(a) for x in a]; b=[x/sum(b) for x in b]
    # Adjacent hue bins share evidence, including wraparound at red.
    smooth=lambda s:[.2*s[i-1]+.6*s[i]+.2*s[(i+1)%12] for i in range(12)]
    return min(1.,sum(min(x,y) for x,y in zip(smooth(a),smooth(b))))


def catalog(refs):
    refs,_=preflight(refs); bank={}
    for r in refs:
        key=r['sha256']
        if key not in bank:
            with Image.open(BytesIO(r['image'])) as src: bank[key]=signature(ImageOps.exif_transpose(src))
    return refs,bank


def assess(row,query,bank,margin=.2):
    if not valid_score(margin): raise ValueError('Invalid colour margin')
    evidence=[]
    for c in row.get('candidates',[])[:2]:
        k=c.get('sha256'); score=compare(query,bank.get(k)) if isinstance(k,str) else None
        evidence.append(dict(sha256=k,reviewed=c.get('reviewed') is True,similarity=score))
    issues=[]
    if len(evidence)<2: issues.append('insufficient_candidates')
    elif evidence[0]['sha256']==evidence[1]['sha256']: issues.append('shared_reference')
    elif not all(e['reviewed'] and e['similarity'] is not None for e in evidence): issues.append('chromatic_evidence_unavailable')
    else:
        a,b=[e['similarity'] for e in evidence]
        if abs(a-b)<=margin: issues.append('ambiguous_chromatic_markings')
        elif b>a: issues.append('chromatic_rank_conflict')
    return dict(row,chromatic_evidence=evidence,chromatic_issues=issues,confirmed=False,valuation_allowed=False)


def summarize(rows):
    return dict(total=len(rows),issue_counts=dict(Counter(i for r in rows for i in r['chromatic_issues'])),accuracy_verified=False)
