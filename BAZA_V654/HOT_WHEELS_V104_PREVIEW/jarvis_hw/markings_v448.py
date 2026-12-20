"""Spatial signatures of contrasting paint. Never infer rarity."""
from PIL import ImageFilter
from .mask_v442 import segment
from statistics import median

def signature(crop):
    pair=segment(crop.convert('RGB').resize((64,24)).filter(ImageFilter.MedianFilter(3)))
    if pair is None:return None
    mask,body=pair
    mask=mask.resize((48,16))
    body=body.resize((48,16))
    pts=[(x,y) for y in range(4,13) for x in range(4,44) if mask.getpixel((x,y))>200]
    if len(pts)<80:return None
    base=list(map(median,zip(*(body.getpixel(p) for p in pts))))
    grid=[0]*30
    for x,y in pts:
        if max(abs(i-j) for i,j in zip(base,body.getpixel((x,y))))>60:
            grid[(y-4)//3*10+(x-4)//4]+=1
    return grid if sum(grid)>=8 else None

def similarity(a,b):
    if not a or not b:return None
    mirror=sum([b[i:i+10][::-1] for i in range(0,30,10)],[])
    return max(sum(min(x,y) for x,y in zip(a,v))/sum(max(x,y) for x,y in zip(a,v)) for v in (b,mirror))
