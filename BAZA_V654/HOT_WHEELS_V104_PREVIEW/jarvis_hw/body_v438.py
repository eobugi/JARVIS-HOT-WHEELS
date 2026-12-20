import colorsys
from PIL import ImageFilter,ImageOps
from .mask_v442 import segment

def features(crop):
    if min(crop.size)<8:return None
    pair=segment(crop.convert('RGB').resize((64,24)).filter(ImageFilter.MedianFilter(3)))
    if not pair:return None
    mask,body=pair
    colors=[0]*15
    for y in range(body.height//5,body.height*4//5):
        for x in range(64):
            if mask.getpixel((x,y)):
                h,s,v=colorsys.rgb_to_hsv(*(i/255 for i in body.getpixel((x,y))))
                k=12 if v<.19 else (13 if v<.6 else 14) if s<.20 else round(h*12)%12
                colors[k]+=1
    if sum(colors)<30:return None
    gray=ImageOps.grayscale(body.resize((48,16)))
    marks=[]
    for y in range(2,14,4):
        for x in range(0,48,6):
            low,high=gray.crop((x,y,x+6,y+4)).getextrema()
            marks.append((high-low)/255)
    return dict(color=[n/sum(colors) for n in colors],
                shape=[v/255 for v in mask.resize((12,6)).tobytes()]+[mask.height/24],
                decals=marks)
