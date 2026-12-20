"""Limited translation search with an explicit penalty for lost support."""
from PIL import ImageOps,ImageChops,ImageStat
from .light_v455 import normalize

def template(im):
    return normalize(im).resize((32,12)).convert('L')

def align(query,ref):
    scores=[]
    for flip,im in enumerate((ref,ImageOps.mirror(ref))):
        for dx in range(-3,4):
            for dy in range(-2,3):
                a=query.crop((3,2,29,10))
                b=im.crop((3+dx,2+dy,29+dx,10+dy))
                diff=ImageStat.Stat(ImageChops.difference(a,b)).mean[0]
                scores.append((diff+1.6*(abs(dx)+abs(dy))+flip,flip,dx,dy))
    cost,flip,x,y=min(scores)
    return dict(score=max(0,1-cost/100),mirror=bool(flip),dx=x,dy=y)
