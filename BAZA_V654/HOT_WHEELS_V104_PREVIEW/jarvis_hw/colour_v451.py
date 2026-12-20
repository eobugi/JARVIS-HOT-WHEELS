"""Local appearance measured on the central body band. Compare both viewing directions."""
import colorsys
from PIL import ImageOps,ImageFilter
def describe(image):
    im=image.convert('RGB').resize((60,24)).filter(ImageFilter.MedianFilter(3))
    gray=ImageOps.grayscale(im)
    bins=[0]*16
    grid=[]
    for y in range(4,20,4):
        row=[]
        for x in range(6,54,6):
            pixels=[im.getpixel((u,v)) for u in range(x,x+6) for v in range(y,y+4)]
            for rgb in pixels:
                h,s,v=colorsys.rgb_to_hsv(*(i/255 for i in rgb))
                k=12+min(3,int(v*4)) if s<.20 or v<.16 else round(h*12)%12
                bins[k]+=1
            row.append(tuple(sum(channel)/len(channel) for channel in zip(*pixels)))
        grid.append(row)
    return [n/sum(bins) for n in bins],grid
def match(a,b):
    common=sum(min(x,y) for x,y in zip(a[0],b[0]))
    def cost(reverse):
        return sum(abs(x-y) for u,v in zip(a[1],b[1]) for p,q in zip(u,v[::-1] if reverse else v)
                   for x,y in zip(p,q))/(32*3*255)
    return .52*common+.48*(1-min(cost(False),cost(True)))
