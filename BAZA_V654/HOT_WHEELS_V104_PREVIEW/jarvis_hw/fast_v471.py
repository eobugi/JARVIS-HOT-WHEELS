"""Precompute reference shifts once per bank. Equivalent absolute pixel distance."""
from PIL import ImageOps,ImageChops
def shifts(ref):
    return [(im.crop((3+x,2+y,29+x,10+y)),flip,x,y)
            for flip,im in enumerate((ref,ImageOps.mirror(ref)))
            for x in range(-3,4) for y in range(-2,3)]

def fit(q,variants):
    patch=q.crop((3,2,29,10))
    cost,flip,x,y=min((sum(ImageChops.difference(patch,other).tobytes())/208+
                       1.6*(abs(dx)+abs(dy))+f,f,dx,dy) for other,f,dx,dy in variants)
    return dict(score=max(0,1-cost/100),mirror=bool(flip),dx=x,dy=y)
