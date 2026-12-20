"""Continuous hue evidence from saturated central body pixels."""
import colorsys,math
from PIL import ImageFilter
def paint(im):
    im=im.convert('RGB').resize((48,20)).filter(ImageFilter.MedianFilter(3))
    x=y=weight=0
    for j in range(4,17):
        for i in range(9,39):
            rgb=im.getpixel((i,j))
            if max(rgb)-min(rgb)<19 or max(rgb)<45:continue
            hue,s,v=colorsys.rgb_to_hsv(*(n/255 for n in rgb))
            w=max(0,s-.18)
            x+=w*math.cos(2*math.pi*hue)
            y+=w*math.sin(2*math.pi*hue)
            weight+=w
    length=math.hypot(x,y)
    if length<9 or length<.62*weight:return None
    return (math.atan2(y,x)*180/math.pi)%360

def distance(a,b):
    if a is None or b is None:return None
    return abs((a-b+180)%360-180)

def tone(im):
    hue=paint(im)
    if hue is not None:return hue
    # In dark paint, require a coherent cool patch instead of amplifying gray noise.
    p=im.convert('RGB').resize((32,14))
    cool=[(r,g,b) for y in range(3,13) for x in range(6,26)
          for r,g,b in [p.getpixel((x,y))] if b-max(r,g)>=6 and b>32]
    if len(cool)<20:return None
    r,g,b=[sum(channel)/len(cool) for channel in zip(*cool)]
    return 200 if g-r>(b-r)*.45 else 232
