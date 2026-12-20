"""Estimate foreground relative to the card border, including light paint."""
from PIL import Image,ImageFilter
from statistics import median

def segment(im):
    border=[im.getpixel((x,y)) for x in range(64) for y in (0,23)]
    bg=list(map(median,zip(*border)))
    mask=Image.new('L',im.size)
    for y in range(2,23):
        for x in range(2,62):
            rgb=im.getpixel((x,y))
            if y<5 and rgb[2]>rgb[0]+55:continue
            if max(abs(a-b) for a,b in zip(bg,rgb))>=16:mask.putpixel((x,y),255)
    mask=mask.filter(ImageFilter.MaxFilter(3)).filter(ImageFilter.MinFilter(3))
    rows=[y for y in range(24) if sum(mask.crop((0,y,64,y+1)).tobytes())>=15*255]
    if len(rows)<4:return None
    lo=hi=min(rows,key=lambda y:abs(13-y))
    while lo-1 in rows:lo-=1
    while hi+1 in rows:hi+=1
    if hi-lo<3:return None
    return mask.crop((0,lo,64,hi+1)),im.crop((0,lo,64,hi+1))
