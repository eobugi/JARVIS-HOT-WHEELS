"""Conservative central crop colour evidence, not an identity classifier."""
from PIL import Image
from .paint_v472 import paint,distance
from statistics import median

def describe(im):
    p=im.convert('RGB').resize((48,24)).crop((10,5,38,19))
    pixels=list(p.get_flattened_data() if hasattr(p,"get_flattened_data") else p.getdata()); bright=median(max(x) for x in pixels)
    chromatic=sum(max(x)-min(x)>=30 for x in pixels)/len(pixels)
    hue=paint(im) if chromatic>=.35 else None
    return {'hue':hue,'brightness':bright,'chromatic':chromatic}

def penalty(a,b):
    d=distance(a['hue'],b['hue'])
    return .08*min(1,max(0,(d-25)/90)) if d is not None else 0.
