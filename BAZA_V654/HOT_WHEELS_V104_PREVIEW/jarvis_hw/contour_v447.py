from PIL import ImageFilter
from .mask_v442 import segment

def outline(crop):
    pair=segment(crop.convert('RGB').resize((64,24)).filter(ImageFilter.MedianFilter(3)))
    if pair is None:return None
    mask=pair[0]
    x,y,r,t=mask.getbbox()
    m=mask.crop((x,y,r,t)).resize((24,16))
    profile=[]
    for col in range(24):
        rows=[i for i in range(16) if m.getpixel((col,i))>=128]
        profile.append((min(rows)/16,(15-max(rows))/16,len(rows)/16) if rows else (1,1,0))
    return dict(profile=profile,ratio=(r-x)/(t-y))

def similarity(a,b):
    if not a or not b:return None
    def cost(p):
        return sum(abs(x-y) for u,v in zip(a['profile'],p) for x,y in zip(u,v))/72
    return .8*(1-min(cost(b['profile']),cost(b['profile'][::-1])))+.2*min(a['ratio'],b['ratio'])/max(a['ratio'],b['ratio'])
